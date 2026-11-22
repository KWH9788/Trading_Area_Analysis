"""Append the next quarter when both Seoul sales and store releases are available."""

import argparse
from datetime import datetime, time, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import sys

from refresh_dong_population import PAGE_SIZE, RefreshError, request_page, run_job

SALES = "VwsmAdstrdSelngW"
STORES = "VwsmAdstrdStorW"
TARGETS = {SALES: "sales_2026", STORES: "stores_2026"}
KEY_FIELDS = {
    "STDR_YYQU_CD": "기준_년분기_코드", "ADSTRD_CD": "행정동_코드", "ADSTRD_CD_NM": "행정동_코드_명",
    "SVC_INDUTY_CD": "서비스_업종_코드", "SVC_INDUTY_CD_NM": "서비스_업종_코드_명",
}
SEGMENTS = {
    "MDWK": "주중", "WKEND": "주말", "MON": "월요일", "TUES": "화요일", "WED": "수요일",
    "THUR": "목요일", "FRI": "금요일", "SAT": "토요일", "SUN": "일요일",
    "ML": "남성", "FML": "여성", **{f"AGRDE_{age}": f"연령대_{age}" for age in range(10, 60, 10)},
    "AGRDE_60_ABOVE": "연령대_60_이상",
}
HOUR_BANDS = ("00_06", "06_11", "11_14", "14_17", "17_21", "21_24")
SALES_FIELDS = {**KEY_FIELDS, "THSMON_SELNG_AMT": "당월_매출_금액", "THSMON_SELNG_CO": "당월_매출_건수"}
for suffix, metric in (("AMT", "금액"), ("CO", "건수")):
    SALES_FIELDS.update({f"{segment}_SELNG_{suffix}": f"{label}_매출_{metric}" for segment, label in SEGMENTS.items()})
    for band in HOUR_BANDS:
        start, end = band.split("_")
        # The historical CSV table uses the end hour in its legacy transaction-count headers.
        label = start if suffix == "AMT" else "건수"
        SALES_FIELDS[f"TMZON_{band}_SELNG_{suffix}"] = f"시간대_{label}~{end}_매출_{metric}"
FIELDS = {
    SALES: SALES_FIELDS,
    STORES: {
        **KEY_FIELDS, "SIMILR_INDUTY_STOR_CO": "전체_점포_수", "STOR_CO": "일반_점포_수", "FRC_STOR_CO": "프랜차이즈_점포_수",
        "OPBIZ_RT": "개업_율", "OPBIZ_STOR_CO": "개업_점포_수", "CLSBIZ_RT": "폐업_률", "CLSBIZ_STOR_CO": "폐업_점포_수",
    },
}


def fetch_rows(key, service, quarter, first, last, fetch):
    try:
        payload = fetch(key, service, quarter, first, last)
        page = payload.get(service, payload)
        code = page["RESULT"]["CODE"]
        if code == "INFO-200" and first == 1:
            return 0, []
        if code != "INFO-000":
            raise RefreshError(f"{service} rejected page {first} for {quarter}")
        count = int(page["list_total_count"])
        rows = page["row"]
        if count <= 0 or not isinstance(rows, list) or len(rows) != min(last, count) - first + 1:
            raise RefreshError(f"incomplete {service} page {first} for {quarter}")
        return count, rows
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise RefreshError(f"unexpected {service} response for {quarter}") from exc


def normalize(row, service, quarter):
    try:
        values = tuple(None if row[field] is None else str(row[field]).strip() or None for field in FIELDS[service])
    except (KeyError, TypeError) as exc:
        raise RefreshError(f"missing {service} fields for {quarter}") from exc
    if (values[0] != str(quarter) or not re.fullmatch(r"[0-9]{8}", values[1] or "")
            or not re.fullmatch(r"[A-Z]{2}[0-9]{6}", values[3] or "")):
        raise RefreshError(f"invalid {service} key for {quarter}")
    numbers = []
    for field, value in zip(list(FIELDS[service])[len(KEY_FIELDS):], values[len(KEY_FIELDS):]):
        if value is None:
            numbers.append(None)
            continue
        try:
            number = Decimal(value)
        except InvalidOperation as exc:
            raise RefreshError(f"invalid {service} value for {quarter}") from exc
        rate = field.endswith("_RT")
        if (not number.is_finite() or not -(2**63) <= number < 2**63
                or (service == STORES and number < 0) or (not rate and number != number.to_integral_value())):
            raise RefreshError(f"invalid {service} value for {quarter}")
        numbers.append(format(number, "f") if rate else str(int(number)))
    return (*values[:len(KEY_FIELDS)], *numbers)


def collect_quarter(key, service, quarter, count, fetch):
    rows = []
    keys = set()
    for first in range(1, count + 1, PAGE_SIZE):
        current_count, batch = fetch_rows(key, service, quarter, first, min(first + PAGE_SIZE - 1, count), fetch)
        if current_count != count:
            raise RefreshError(f"{service} row count changed for {quarter}")
        for row in batch:
            record = normalize(row, service, quarter)
            record_key = (record[1], record[3])
            if record_key in keys:
                raise RefreshError(f"duplicate {service} key for {quarter}")
            keys.add(record_key)
            rows.append(record)
    return rows


def next_quarter(connection):
    latest = connection.execute("SELECT max(quarter) FROM dong_stats.industry_quarter").fetchone()[0]
    if latest is None:
        raise RefreshError("load the historical industry statistics before starting refresh")
    return latest + (7 if latest % 10 == 4 else 1)


def publish(connection, quarter, datasets, stats_sql, collected_at):
    from psycopg import sql

    start = "-- BEGIN QUARTER CALCULATION\n"
    end = "\n-- END QUARTER INSERT SOURCE"
    calculation = stats_sql.split(start, 1)[-1].split(end, 1)[0]
    if start not in stats_sql or end not in stats_sql:
        raise RefreshError("industry SQL is missing the incremental calculation markers")
    metrics, insert = calculation.rsplit("INSERT INTO dong_stats.industry_quarter", 1)
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended('dong_stats.industry_quarter', 0))")
        if next_quarter(connection) != quarter:
            raise RefreshError(f"expected next quarter changed before publishing {quarter}")
        for service, rows in datasets.items():
            table = sql.Identifier("dong_raw", TARGETS[service])
            if cursor.execute(sql.SQL('SELECT 1 FROM {} WHERE "기준_년분기_코드" = %s LIMIT 1').format(table),
                              (str(quarter),)).fetchone():
                raise RefreshError(f"destination already has raw rows for {quarter}")
            columns = sql.SQL(", ").join(map(sql.Identifier, FIELDS[service].values()))
            with cursor.copy(sql.SQL("COPY {} ({}) FROM STDIN").format(table, columns)) as copy:
                for row in rows:
                    copy.write_row(row)
        cursor.execute("SELECT set_config('trading.industry_refresh_quarter', %s, true)", (str(quarter),))
        cursor.execute(metrics)
        cursor.execute("INSERT INTO dong_stats.industry_quarter" + insert + " WHERE quarter = %s", (quarter,))
        published_rows = cursor.rowcount
        cursor.execute("INSERT INTO dong_stats.industry_quarter_refresh "
                       "(quarter, sales_rows, store_rows, published_rows, collected_at) VALUES (%s, %s, %s, %s, %s)",
                       (quarter, len(datasets[SALES]), len(datasets[STORES]), published_rows, collected_at))
    return published_rows


def refresh(connection, key, today, stats_sql, fetch=request_page):
    if not connection.execute("SELECT pg_try_advisory_lock(%s, %s)", (83541, 22175)).fetchone()[0]:
        print("skip: industry refresh already running", flush=True)
        return
    quarter = next_quarter(connection)
    if quarter >= today.year * 10 + (today.month - 1) // 3 + 1:
        return
    counts = {service: fetch_rows(key, service, quarter, 1, 1, fetch)[0] for service in TARGETS}
    if not all(counts.values()):
        print(f"waiting for both releases for {quarter}: sales={counts[SALES]} stores={counts[STORES]}", flush=True)
        return
    datasets = {service: collect_quarter(key, service, quarter, count, fetch) for service, count in counts.items()}
    published_rows = publish(connection, quarter, datasets, stats_sql, datetime.now(timezone.utc))
    print(f"published quarter={quarter} sales={counts[SALES]} stores={counts[STORES]} metrics={published_rows}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--stats-sql", type=Path, required=True)
    parser.add_argument("--daily", action="store_true")
    parser.add_argument("--acknowledge-http", action="store_true", required=True)
    args = parser.parse_args()
    try:
        stats_sql = args.stats_sql.read_text(encoding="utf-8")
    except OSError:
        print("cannot read the industry calculation SQL", file=sys.stderr)
        return 1
    return run_job(args, lambda connection, key, today: refresh(connection, key, today, stats_sql), time(9, 15))


if __name__ == "__main__":
    sys.exit(main())
