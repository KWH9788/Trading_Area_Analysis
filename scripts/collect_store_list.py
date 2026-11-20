"""Collect a reference-area store list from the SEMAS Open API."""

import argparse
from datetime import datetime, timezone
from getpass import getpass
import hashlib
from http.client import HTTPException, HTTPSConnection
import json
import math
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote, urlencode
from uuid import uuid4

import psycopg
from shapely.geometry import Point, shape


AREAS = ("3110002", "3110003")
HOST = "apis.data.go.kr"
ENDPOINT = "/B553077/api/open/sdsc2/storeListInRectangle"
PAGE_SIZE = 100
MAX_PAGES = 30


class CollectionError(Exception):
    """A failure code safe to record without logging the request or response."""


def load_boundary(path, area):
    raw = path.read_bytes()
    document = json.loads(raw)
    features = [feature for feature in document["features"]
                if feature.get("id") == area and feature["properties"].get("areaCode") == area]
    if document.get("type") != "FeatureCollection" or len(features) != 1:
        raise CollectionError("invalid_boundary")
    boundary = shape(features[0]["geometry"])
    if boundary.geom_type not in ("Polygon", "MultiPolygon") or boundary.is_empty or not boundary.is_valid:
        raise CollectionError("invalid_boundary")
    west, south, east, north = boundary.bounds
    if not (126 < west < east < 128 and 37 < south < north < 38):
        raise CollectionError("invalid_boundary")
    return boundary, hashlib.sha256(raw).hexdigest()


def fetch_page(page, params, key):
    connection = HTTPSConnection(HOST, timeout=20)
    try:
        query = urlencode({**params, "ServiceKey": key, "pageNo": page, "numOfRows": PAGE_SIZE, "type": "json"})
        connection.request("GET", ENDPOINT + "?" + query)
        response = connection.getresponse()
        if response.status == 429:
            raise CollectionError("source_rate_limit")
        data = response.read(4 * 1024 * 1024 + 1)
        if b"SERVICE_KEY_IS_NOT_REGISTERED" in data:
            raise CollectionError("source_key_rejected")
        if response.status in (401, 403):
            raise CollectionError("source_permission_error")
        if response.status != 200:
            raise CollectionError("source_http_error")
        if len(data) > 4 * 1024 * 1024:
            raise CollectionError("response_too_large")
        if any(value.encode() in data for value in {key, quote(key, safe="")}):
            raise CollectionError("credential_in_response")
        return data
    except (OSError, HTTPException):
        raise CollectionError("source_connection_error") from None
    finally:
        connection.close()


def page_number(value):
    if isinstance(value, bool) or not re.fullmatch("[0-9]{1,10}", str(value)):
        raise CollectionError("invalid_pagination")
    return int(value)


def text_field(item, field):
    value = item.get(field)
    if not isinstance(value, str):
        return None
    return value.strip() or None


def coordinate(item, field, minimum, maximum):
    value = item.get(field)
    if isinstance(value, bool):
        return None
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) and minimum <= value <= maximum else None


def collect(boundary, request, archive):
    west, south, east, north = boundary.bounds
    bounds = dict(zip(("minx", "miny", "maxx", "maxy"),
                      (west - 1e-7, south - 1e-7, east + 1e-7, north + 1e-7), strict=True))
    metadata = None
    seen = set()
    stores = []
    unmapped = outside = 0
    for page in range(1, MAX_PAGES + 1):
        raw = request(page, bounds)
        try:
            document = json.loads(raw)
            header = document["header"]
            code = str(header["resultCode"])
        except (ValueError, TypeError, KeyError):
            raise CollectionError("invalid_response") from None
        if code != "00":
            raise CollectionError("source_result_error")
        (archive / f"page-{page:03}.json").write_bytes(raw)
        try:
            body = document["body"]
            items = body["items"]
            current, size, total = (page_number(body[field]) for field in ("pageNo", "numOfRows", "totalCount"))
        except (TypeError, KeyError):
            raise CollectionError("invalid_response") from None
        month = header.get("stdrYm")
        if month not in (None, "") and not re.fullmatch(r"[0-9]{4}(0[1-9]|1[0-2])", str(month)):
            raise CollectionError("invalid_reference_month")
        month = str(month) if month not in (None, "") else None
        if not 1 <= size <= PAGE_SIZE or current != page or not isinstance(items, list):
            raise CollectionError("invalid_pagination")
        if metadata is None:
            metadata = (month, size, total)
        if metadata != (month, size, total) or len(items) != max(0, min(size, total - (page - 1) * size)):
            raise CollectionError("inconsistent_pagination")
        if total > size * MAX_PAGES:
            raise CollectionError("page_budget_exceeded")
        for item in items:
            if not isinstance(item, dict):
                raise CollectionError("invalid_store")
            business_id = text_field(item, "bizesId")
            name = text_field(item, "bizesNm")
            if not business_id or not name:
                raise CollectionError("invalid_store")
            if business_id in seen:
                raise CollectionError("duplicate_source_id")
            seen.add(business_id)
            lon, lat = coordinate(item, "lon", 126, 128), coordinate(item, "lat", 37, 38)
            if lon is None or lat is None:
                unmapped += 1
            elif boundary.covers(Point(lon, lat)):
                optional = ("brchNm", "indsSclsCd", "indsSclsNm", "rdnmAdr")
                stores.append((business_id, name, *(text_field(item, name) for name in optional), lon, lat))
            else:
                outside += 1
        if len(seen) == total:
            return month, total, unmapped, outside, stores
    raise CollectionError("page_budget_exceeded")


def synchronize(connection, area, boundary, sha, request, raw_root):
    source = "semas_store:" + area
    run_id = uuid4()
    if not connection.execute("SELECT pg_try_advisory_lock(hashtextextended(%s, 0))", (source,)).fetchone()[0]:
        raise CollectionError("collection_already_running")
    try:
        connection.execute("""
            UPDATE collection_run SET status='failed', failure_reason='interrupted', finished_at=CURRENT_TIMESTAMP
            WHERE source=%s AND status='running'
            """, (source,))
        connection.execute("""
            INSERT INTO collection_run (id, source, started_at, status)
            VALUES (%s, %s, CURRENT_TIMESTAMP, 'running')
            """, (run_id, source))
        try:
            archive = raw_root / str(run_id)
            archive.mkdir(parents=True, exist_ok=False)
            month, total, unmapped, outside, stores = collect(boundary, request, archive)
            with connection.transaction(), connection.cursor() as cursor:
                cursor.execute("""
                    INSERT INTO store_snapshot
                        (area_code, run_id, collected_at, reference_month, boundary_sha256,
                         source_count, unmapped_count, outside_count, store_count)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (area_code) DO UPDATE SET run_id=EXCLUDED.run_id, collected_at=EXCLUDED.collected_at,
                        reference_month=EXCLUDED.reference_month, boundary_sha256=EXCLUDED.boundary_sha256,
                        source_count=EXCLUDED.source_count, unmapped_count=EXCLUDED.unmapped_count,
                        outside_count=EXCLUDED.outside_count, store_count=EXCLUDED.store_count
                    """, (area, run_id, datetime.now(timezone.utc), month, sha, total, unmapped, outside, len(stores)))
                cursor.executemany("""
                    INSERT INTO store_listing
                        (area_code, run_id, business_id, name, branch_name, industry_code,
                         industry_name, road_address, longitude, latitude)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (area_code, business_id) DO UPDATE SET run_id=EXCLUDED.run_id, name=EXCLUDED.name,
                        branch_name=EXCLUDED.branch_name, industry_code=EXCLUDED.industry_code,
                        industry_name=EXCLUDED.industry_name, road_address=EXCLUDED.road_address,
                        longitude=EXCLUDED.longitude, latitude=EXCLUDED.latitude
                    """, [(area, run_id, *store) for store in stores])
                cursor.execute("UPDATE collection_run SET status='success', finished_at=CURRENT_TIMESTAMP WHERE id=%s",
                               (run_id,))
            return dict(runId=str(run_id), areaCode=area, sourceCount=total, unmappedCount=unmapped,
                        outsideCount=outside, storeCount=len(stores), status="success")
        except (CollectionError, OSError, psycopg.Error, KeyboardInterrupt) as exc:
            if isinstance(exc, CollectionError):
                reason = str(exc)
            elif isinstance(exc, KeyboardInterrupt):
                reason = "interrupted"
            else:
                reason = "database_error" if isinstance(exc, psycopg.Error) else "archive_error"
            try:
                connection.execute("""
                    UPDATE collection_run SET status='failed', failure_reason=%s, finished_at=CURRENT_TIMESTAMP
                    WHERE id=%s AND status='running'
                    """, (reason, run_id))
            except psycopg.Error:
                pass
            raise CollectionError(reason) from None
    finally:
        try:
            connection.execute("SELECT pg_advisory_unlock(hashtextextended(%s, 0))", (source,))
        except psycopg.Error:
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--area", choices=AREAS, required=True)
    parser.add_argument("--boundaries", type=Path, default=Path("data/processed/d9-boundaries.geojson"))
    args = parser.parse_args()
    try:
        boundary, sha = load_boundary(args.boundaries, args.area)
        dsn = os.environ.get("D12_STORE_DSN")
        if not dsn or not dsn.strip():
            raise CollectionError("database_configuration_missing")
        key = os.environ.get("SEMAS_SERVICE_KEY")
        if not key and not sys.stdin.isatty():
            raise CollectionError("service_key_missing")
        key = (key or getpass("SEMAS API key (decoded): ")).strip()
        if not key or not key.isascii() or "%" in key or any(character.isspace() for character in key):
            raise CollectionError("invalid_service_key")
        with psycopg.connect(dsn, autocommit=True, connect_timeout=10) as connection:
            result = synchronize(connection, args.area, boundary, sha,
                                 lambda page, params: fetch_page(page, params, key),
                                 Path("data/raw/semas-store-lists"))
    except CollectionError as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}))
        return 1
    except (OSError, ValueError, TypeError, KeyError, psycopg.Error, EOFError, KeyboardInterrupt) as exc:
        print(json.dumps({"status": "failed", "reason": type(exc).__name__}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
