"""Load and reconcile the frozen Seoul 2025 quarterly files in PostgreSQL."""

import argparse
import csv
import hashlib
import io
import json
import os
from collections import Counter
from datetime import datetime
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import psycopg

from evals.check_quarter_raw import KEYS, METRICS


MANIFEST = Path(__file__).with_name("d7-quarter-input-v1.json")
SALES_COLUMNS = dict(zip((*KEYS, "TRDAR_CD_NM", *METRICS["sales"]), (
    "기준_년분기_코드", "상권_구분_코드", "상권_코드", "서비스_업종_코드", "상권_코드_명",
    "당월_매출_금액", "당월_매출_건수",
), strict=True))
DB_COLUMNS = "source, quarter, area_code, industry_code, raw_json, raw_file, raw_sha256, probe_id, collected_at"


def read_source(directory, manifest, source):
    spec = manifest["sources"][source]
    archive = spec["archive"]
    columns = SALES_COLUMNS if source == "sales" else {
        field: field.lower() for field in (*KEYS, "TRDAR_CD_NM", *METRICS[source])
    }
    counts = Counter()
    seen = set()
    selected = {}
    with (directory / archive).open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
        if digest != spec["sha256"]:
            raise ValueError(f"{archive}: SHA-256 mismatch")
        file.seek(0)
        with ZipFile(file) as zipped:
            members = zipped.infolist()
            if len(members) != 1 or not members[0].filename.lower().endswith(".csv"):
                raise ValueError(f"{archive}: expected exactly one CSV member")
            with zipped.open(members[0]) as member, io.TextIOWrapper(member, encoding="cp949", newline="") as stream:
                for row in select_rows(stream, columns, manifest, source, counts, seen):
                    quarter, area, industry = (row[field] for field in (KEYS[0], KEYS[2], KEYS[3]))
                    selected[(source, quarter, area, industry)] = (
                        row, archive, digest, manifest["version"], datetime.fromisoformat(spec["downloaded_at"]),
                    )
    expected = {(source, quarter, area, manifest["industry"])
                for quarter in manifest["quarters"] for area in manifest["areas"]}
    if selected.keys() != expected:
        raise ValueError(f"{archive}: comparison coverage mismatch, missing={sorted(expected - selected.keys())}")
    if dict(counts) != spec["rows"]:
        raise ValueError(f"{archive}: raw quarter counts differ from the manifest")
    return selected, {"raw_by_quarter": dict(sorted(counts.items())), "selected": len(selected),
                      "outside_selection": sum(counts.values()) - len(selected)}


def select_rows(stream, columns, manifest, source, counts, seen):
    reader = csv.reader(stream, strict=True)
    header = next(reader, [])
    if len(header) != len(set(header)) or not set(columns.values()).issubset(header):
        raise ValueError(f"{source}: missing or duplicate CSV headers")
    indices = {field: header.index(column) for field, column in columns.items()}
    for values in reader:
        if len(values) != len(header):
            raise ValueError(f"{source}: malformed row at line {reader.line_num}")
        quarter, area_type, area, industry = key = tuple(values[indices[field]] for field in KEYS)
        if quarter not in manifest["quarters"] or any(not value or value != value.strip() for value in key):
            raise ValueError(f"{source}: missing or invalid key at line {reader.line_num}")
        if key in seen:
            raise ValueError(f"{source}: duplicate candidate key {key}")
        seen.add(key)
        counts[quarter] += 1
        if area not in manifest["areas"] or industry != manifest["industry"]:
            continue
        if area_type != manifest["area_type"] or values[indices["TRDAR_CD_NM"]] != manifest["areas"][area]:
            raise ValueError(f"{source}: unexpected type or name for comparison key {key}")
        row = {**dict(zip(KEYS, key, strict=True)), "TRDAR_CD_NM": values[indices["TRDAR_CD_NM"]]}
        for field in METRICS[source]:
            value = values[indices[field]]
            if not value.isascii() or not value.isdecimal():
                raise ValueError(f"{source}: missing or invalid {field} for {key}")
            row[field] = int(value)
        if source == "stores" and row["SIMILR_INDUTY_STOR_CO"] != row["STOR_CO"] + row["FRC_STOR_CO"]:
            raise ValueError(f"{source}: store components do not sum to the total for {key}")
        yield row


def reconcile(connection, expected, load):
    with connection.transaction(), connection.cursor() as cursor:
        if load:
            cursor.execute("LOCK TABLE quarterly_observation IN SHARE ROW EXCLUSIVE MODE")
        else:
            cursor.execute("SET TRANSACTION READ ONLY")
        cursor.execute(f"SELECT {DB_COLUMNS} FROM quarterly_observation")
        stored = {row[:4]: (json.loads(row[4]), *row[5:]) for row in cursor}
        if stored.keys() - expected.keys() or any(expected[key] != value for key, value in stored.items()):
            raise ValueError("DB contains conflicting rows or a different input version. Use a dedicated D7 DB.")
        missing = expected.keys() - stored.keys()
        if load and missing:
            cursor.executemany(
                f"INSERT INTO quarterly_observation ({DB_COLUMNS}) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                [(*key, json.dumps(expected[key][0], ensure_ascii=False), *expected[key][1:])
                 for key in sorted(missing)],
            )
            cursor.execute(f"SELECT {DB_COLUMNS} FROM quarterly_observation")
            stored = {row[:4]: (json.loads(row[4]), *row[5:]) for row in cursor}
        if stored != expected:
            raise ValueError(f"DB reconciliation failed: expected {len(expected)} rows, found {len(stored)}")
    return {"rows": len(stored), "inserted": len(missing), "already_present": len(stored) - len(missing)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_dir", type=Path)
    parser.add_argument("--load", action="store_true", help="Load into a dedicated D7 DB before checking")
    args = parser.parse_args()
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        expected, sources = {}, {}
        for source in METRICS:
            rows, sources[source] = read_source(args.raw_dir, manifest, source)
            expected.update(rows)
        with psycopg.connect(os.environ["D7_QUARTER_DSN"], connect_timeout=10) as connection:
            database = reconcile(connection, expected, args.load)
    except psycopg.Error as exc:
        print(json.dumps({"passed": False, "error": type(exc).__name__, "sqlstate": exc.sqlstate}))
        return 1
    except (OSError, ValueError, KeyError, csv.Error, BadZipFile) as exc:
        print(json.dumps({"passed": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps({"passed": True, "version": manifest["version"], "quarters": manifest["quarters"],
                      "sources": sources, "database": database}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
