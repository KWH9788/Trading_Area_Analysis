"""Append daily observations from Seoul's 250 m administrative-dong population API."""

import argparse
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import sys
from time import sleep

from run_population_loop import database_config, read_key

SERVICE = "Spop250mLocalResdDong"
SEOUL = timezone(timedelta(hours=9))
PAGE_SIZE = 1000
MAX_DAYS_PER_RUN = 31
AGES = [(0, "0~9세"), *((age, f"{age}~{age + 4}세") for age in range(10, 70, 5)), (70, "70세 이상")]
FIELDS = [("YMD", "일자"), ("TT", "시간"), ("H_DNG_CD", "행정동코드"), ("SPOP", "생활인구합계")]
FIELDS += [(f"{prefix}{age:02d}", f"{sex} {label}")
           for prefix, sex in (("M", "남자"), ("F", "여자")) for age, label in AGES]


class RefreshError(Exception):
    pass


def fetch_page(key, day, first, last):
    return request_page(key, SERVICE, day.strftime("%Y%m%d"), first, last)


def request_page(key, service, period, first, last):
    connection = HTTPConnection("openapi.seoul.go.kr", 8088, timeout=20)
    try:
        connection.request("GET", f"/{key}/json/{service}/{first}/{last}/{period}/")
        with connection.getresponse() as response:
            if response.status != 200:
                raise RefreshError(f"source HTTP {response.status}")
            return json.loads(response.read(), parse_float=Decimal)
    except (OSError, HTTPException, ValueError) as exc:
        raise RefreshError("source connection or JSON error") from exc
    finally:
        connection.close()


def normalize_row(row, day):
    values = tuple(row[field] for field, _ in FIELDS)
    day_text, hour, code, total, *ages = (None if value is None else str(value).strip() for value in values)
    if (day_text != day.strftime("%Y%m%d") or not re.fullmatch(r"[0-9]{1,2}", hour or "")
            or int(hour) not in range(24) or not re.fullmatch(r"[0-9]{8}", code or "")):
        raise RefreshError(f"invalid date, hour or dong code for {day}")
    number = r"[0-9]+(?:\.[0-9]+)?"
    if (not re.fullmatch(number, total or "")
            or any(value not in (None, "", "*") and not re.fullmatch(number, value) for value in ages)):
        raise RefreshError(f"invalid population value for {day}")
    return (day_text, f"{int(hour):02d}", code, total, *ages)


def collect_day(key, day, fetch=fetch_page):
    rows = []
    keys = set()
    total = None
    while total is None or len(rows) < total:
        first = len(rows) + 1
        last = first + PAGE_SIZE - 1 if total is None else min(first + PAGE_SIZE - 1, total)
        try:
            payload = fetch(key, day, first, last)
            page = payload.get(SERVICE, payload)
            code = page["RESULT"]["CODE"]
            if code == "INFO-200" and first == 1:
                return []
            if code != "INFO-000":
                raise RefreshError(f"source rejected page starting at {first} for {day}")
            reported_total = int(page["list_total_count"])
            if reported_total < 1 or (total is not None and reported_total != total):
                raise RefreshError(f"inconsistent row count for {day}")
            total = reported_total
            batch = page["row"]
            if not isinstance(batch, list) or len(batch) != min(last, total) - first + 1:
                raise RefreshError(f"incomplete source page for {day}")
            for row in batch:
                record = normalize_row(row, day)
                observation_key = record[1:3]
                if observation_key in keys:
                    raise RefreshError(f"duplicate source observation for {day}")
                rows.append(record)
                keys.add(observation_key)
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise RefreshError(f"unexpected source format for {day}") from exc

    if len(rows) != 24 * len({row[2] for row in rows}):
        raise RefreshError(f"a dong is missing hourly observations for {day}")
    return rows


def save_day(connection, day, rows, collected_at):
    from psycopg import sql

    columns = sql.SQL(", ").join(sql.Identifier(column) for _, column in FIELDS)
    placeholders = sql.SQL(", ").join(sql.Placeholder() for _ in FIELDS)
    statement = sql.SQL("INSERT INTO dong_raw.population_250m ({}) VALUES ({}) ON CONFLICT DO NOTHING")
    with connection.transaction(), connection.cursor() as cursor:
        cursor.executemany(statement.format(columns, placeholders), rows)
        if cursor.rowcount != len(rows):
            raise RefreshError(f"destination already contains observations for {day}; date not inserted")
        cursor.execute("INSERT INTO dong_raw.population_250m_refresh (observed_on, collected_at, row_count) "
                       "VALUES (%s, %s, %s)", (day, collected_at, len(rows)))


def refresh(connection, key, today, fetch=fetch_page):
    # The session holds this lock until the connection closes, including during API requests.
    if not connection.execute("SELECT pg_try_advisory_lock(%s, %s)", (83541, 23016)).fetchone()[0]:
        print("skip: refresh already running", flush=True)
        return
    latest = connection.execute('SELECT max("일자") FROM dong_raw.population_250m').fetchone()[0]
    if latest is None:
        raise RefreshError("load the historical 250 m files before starting incremental refresh")
    day = date.fromisoformat(latest) + timedelta(days=1)
    for _ in range(MAX_DAYS_PER_RUN):
        if day >= today:
            break
        rows = collect_day(key, day, fetch)
        if not rows:
            print(f"source returned no observations for {day}; will retry from this date", flush=True)
            break
        save_day(connection, day, rows, datetime.now(timezone.utc))
        print(f"inserted {len(rows)} observations for {day}", flush=True)
        day += timedelta(days=1)


def run_job(args, job, run_at, *, schedule_on_start_day=False):
    import psycopg

    try:
        key = read_key(args.key_file)
        url, user, password = database_config(os.environ)
    except (OSError, ValueError) as exc:
        print(f"configuration failed: {type(exc).__name__}", file=sys.stderr)
        return 1

    startup_time = datetime.now(SEOUL) if schedule_on_start_day else None
    while True:
        status = 0
        try:
            with psycopg.connect(url, user=user, password=password, autocommit=True, connect_timeout=10) as connection:
                job(connection, key, datetime.now(SEOUL).date())
        except (RefreshError, psycopg.Error, ValueError) as exc:
            detail = str(exc) if isinstance(exc, RefreshError) else type(exc).__name__
            print(f"refresh failed: {detail}", file=sys.stderr, flush=True)
            status = 1
        if not args.daily:
            return status
        now = datetime.now(SEOUL)
        next_run = datetime.combine(now.date(), run_at, SEOUL)
        if startup_time is None or startup_time.date() != now.date() or startup_time >= next_run:
            next_run += timedelta(days=1)
        startup_time = None
        print(f"next scheduled run: {next_run.isoformat(timespec='minutes')}", flush=True)
        sleep(max(0, (next_run - now).total_seconds()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--daily", action="store_true")
    parser.add_argument("--acknowledge-http", action="store_true", required=True)
    return run_job(parser.parse_args(), refresh, time(15), schedule_on_start_day=True)


if __name__ == "__main__":
    sys.exit(main())
