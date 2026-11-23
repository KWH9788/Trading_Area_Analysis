import contextlib
from datetime import date, datetime, timedelta, timezone
import io
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import refresh_dong_population as population
from refresh_dong_population import FIELDS, SERVICE, RefreshError, collect_day, refresh, save_day

DAY = date(2026, 11, 1)


def source_rows(day, dongs=1):
    return [dict.fromkeys((field for field, _ in FIELDS), "12.34") | {
        "YMD": day.strftime("%Y%m%d"), "TT": str(hour), "H_DNG_CD": f"{11110001 + dong} ", "F20": "*",
    } for dong in range(dongs) for hour in range(24)]


def response(rows, first, last):
    return {SERVICE: {"RESULT": {"CODE": "INFO-000"}, "list_total_count": len(rows), "row": rows[first - 1:last]}}


class SourceTests(unittest.TestCase):
    def test_reads_every_page_and_preserves_suppression(self):
        rows = source_rows(DAY, 43)
        calls = []

        def fetch(key, day, first, last):
            self.assertEqual((key, day), ("test", DAY))
            calls.append((first, last))
            return response(rows, first, last)

        records = collect_day("test", DAY, fetch)
        self.assertEqual(calls, [(1, 1000), (1001, 1032)])
        self.assertEqual(len(records), 1032)
        self.assertEqual(records[0][:4], ("20261101", "00", "11110001", "12.34"))
        self.assertEqual(dict(zip((field for field, _ in FIELDS), records[0]))["F20"], "*")

    def test_rejects_duplicate_wrong_day_and_incomplete_data(self):
        rows = source_rows(DAY)
        for invalid in ([rows[0], *rows[:-1]], rows[:-1], [{**rows[0], "YMD": "20261031"}, *rows[1:]]):
            with self.subTest(count=len(invalid)), self.assertRaises(RefreshError):
                collect_day("test", DAY, lambda key, day, first, last: response(invalid, first, last))
        with self.assertRaisesRegex(RefreshError, "incomplete source page"):
            collect_day("test", DAY, lambda *args: {SERVICE: {
                "RESULT": {"CODE": "INFO-000"}, "list_total_count": len(rows), "row": rows[:-1],
            }})

    def test_distinguishes_pending_date_from_source_failure(self):
        self.assertEqual(collect_day("test", DAY, lambda *args: {"RESULT": {"CODE": "INFO-200"}}), [])
        with self.assertRaises(RefreshError):
            collect_day("test", DAY, lambda *args: {"RESULT": {"CODE": "ERROR-337"}})


class ScheduleTests(unittest.TestCase):
    def test_startup_and_daily_schedule_in_korea_time(self):
        for start_hour, start_minute, job_minutes, expected_runs in (
            (9, 0, 1, ["2026-11-01T15:00+09:00", "2026-11-02T15:00+09:00"]),
            (14, 59, 2, ["2026-11-01T15:00+09:00", "2026-11-02T15:00+09:00"]),
            (15, 0, 1, ["2026-11-02T15:00+09:00"]),
            (16, 0, 1, ["2026-11-02T15:00+09:00"]),
        ):
            with self.subTest(start=(start_hour, start_minute), job_minutes=job_minutes):
                started_at = datetime(2026, 11, 1, start_hour, start_minute, tzinfo=population.SEOUL)
                now = started_at
                calls = []
                waits = []

                def collect(*args):
                    nonlocal now
                    calls.append(now)
                    now += timedelta(minutes=job_minutes)

                def sleep(seconds):
                    nonlocal now
                    waits.append(seconds)
                    if len(waits) == len(expected_runs):
                        raise KeyboardInterrupt
                    now += timedelta(seconds=seconds)

                output = io.StringIO()
                argv = ["refresh_dong_population.py", "--daily", "--acknowledge-http", "--key-file", "unused"]
                database = Mock(connect=Mock(return_value=contextlib.nullcontext()))
                with (patch.dict(sys.modules, {"psycopg": database}),
                      patch.object(sys, "argv", argv), patch.object(population, "read_key", return_value="test"),
                      patch.object(population, "database_config", return_value=("db", "user", "test")),
                      patch.object(population, "datetime", wraps=datetime) as clock,
                      patch.object(population, "sleep", side_effect=sleep),
                      patch.object(population, "refresh", side_effect=collect),
                      contextlib.redirect_stdout(output), self.assertRaises(KeyboardInterrupt)):
                    clock.now.side_effect = lambda tz: now.astimezone(tz)
                    population.main()

                self.assertEqual(output.getvalue().splitlines(),
                                 [f"next scheduled run: {scheduled}" for scheduled in expected_runs])
                self.assertEqual(len(calls), len(expected_runs))
                self.assertEqual(calls[0], started_at)
                if len(calls) == 2:
                    expected_time = datetime.fromisoformat(expected_runs[0])
                    self.assertEqual(calls[1], max(expected_time, started_at + timedelta(minutes=job_minutes)))


@unittest.skipUnless(os.getenv("DONG_POPULATION_TEST_DSN"), "isolated PostgreSQL DSN not configured")
class PersistenceTests(unittest.TestCase):
    def test_daily_refresh_appends_after_history_and_rolls_back_a_partial_conflict(self):
        import psycopg
        from psycopg import sql

        with (psycopg.connect(os.environ["DONG_POPULATION_TEST_DSN"], autocommit=True) as database,
              database.transaction(force_rollback=True)):
            database.execute("CREATE SCHEMA dong_raw")
            if not database.execute("SELECT 1 FROM pg_roles WHERE rolname = 'collector'").fetchone():
                database.execute("CREATE ROLE collector NOLOGIN")
            columns = sql.SQL(", ").join(sql.SQL("{} text").format(sql.Identifier(column)) for _, column in FIELDS)
            database.execute(sql.SQL("CREATE TABLE dong_raw.population_250m ({})").format(columns))
            database.execute((ROOT / "infra/server/dong_population_refresh.sql").read_text(encoding="utf-8"))
            database.execute('INSERT INTO dong_raw.population_250m ("일자", "시간", "행정동코드") '
                             "VALUES ('20261031', '00', '11110001 ')")
            calls = []

            def fetch(key, day, first, last):
                calls.append(day)
                if day == DAY:
                    return response(source_rows(day), first, last)
                return {"RESULT": {"CODE": "INFO-200"}}

            database.execute("SET LOCAL ROLE collector")
            with contextlib.redirect_stdout(io.StringIO()):
                refresh(database, "test", date(2026, 11, 3), fetch)
                refresh(database, "test", date(2026, 11, 3), fetch)
            records = collect_day("test", DAY, fetch)
            unmatched = [(row[0], row[1], "11110002", *row[3:]) for row in records[1:]]
            with self.assertRaisesRegex(RefreshError, "already contains"):
                save_day(database, DAY, [records[0], *unmatched], datetime.now(timezone.utc))
            database.execute("RESET ROLE")

            self.assertEqual(calls, [DAY, date(2026, 11, 2), date(2026, 11, 2), DAY])
            self.assertEqual(database.execute('SELECT max("일자"), count(*) FROM dong_raw.population_250m').fetchone(),
                             ("20261101", 25))
            self.assertEqual(database.execute("SELECT observed_on, row_count FROM dong_raw.population_250m_refresh")
                             .fetchall(), [(DAY, 24)])
            self.assertEqual(database.execute('SELECT DISTINCT "여자 20~24세" FROM dong_raw.population_250m '
                                              'WHERE "일자" = %s', ("20261101",)).fetchall(), [("*",)])
