import contextlib
from datetime import date
from decimal import Decimal
import io
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from refresh_dong_industry import FIELDS, SALES, STORES, RefreshError, collect_quarter, normalize, refresh


def source_row(service, quarter, dong=11110515):
    row = dict.fromkeys(FIELDS[service], 0) | {
        "STDR_YYQU_CD": quarter, "ADSTRD_CD": dong, "ADSTRD_CD_NM": "청운효자동",
        "SVC_INDUTY_CD": "CS100010", "SVC_INDUTY_CD_NM": "커피·음료",
    }
    if service == SALES:
        row.update(THSMON_SELNG_AMT=300, THSMON_SELNG_CO=30)
    else:
        row.update(SIMILR_INDUTY_STOR_CO=15, STOR_CO=14, FRC_STOR_CO=1)
    return row


def response(service, rows, first, last):
    return {service: {"RESULT": {"CODE": "INFO-000"}, "list_total_count": len(rows), "row": rows[first - 1:last]}}


class SourceTests(unittest.TestCase):
    def test_normalizes_exact_decimal_and_scientific_integers_from_the_api(self):
        row = source_row(SALES, 20263) | {"THSMON_SELNG_AMT": Decimal("4.5019103E+9"), "THSMON_SELNG_CO": Decimal("118186.0")}
        self.assertEqual(normalize(row, SALES, 20263)[5:7], ("4501910300", "118186"))
        with self.assertRaises(RefreshError):
            normalize(row | {"THSMON_SELNG_CO": Decimal("0.5")}, SALES, 20263)

    def test_reads_full_pages_with_exact_quarter_and_distinct_keys(self):
        rows = [source_row(SALES, 20263, dong) for dong in range(11110000, 11111002)]
        calls = []

        def fetch(key, service, quarter, first, last):
            calls.append((key, service, quarter, first, last))
            return response(service, rows, first, last)

        received = collect_quarter("test", SALES, 20263, len(rows), fetch)
        self.assertEqual(calls, [("test", SALES, 20263, 1, 1000), ("test", SALES, 20263, 1001, 1002)])
        self.assertEqual(received[0][:7], ("20263", "11110000", "청운효자동", "CS100010", "커피·음료", "300", "30"))
        for bad in ([rows[0], rows[0]], [source_row(SALES, 20262)]):
            with self.assertRaises(RefreshError):
                collect_quarter("test", SALES, 20263, len(bad), lambda k, s, q, f, l: response(s, bad, f, l))


@unittest.skipUnless(os.getenv("DONG_INDUSTRY_REFRESH_TEST_DSN"), "isolated PostgreSQL DSN not configured")
class IndustryPersistenceTests(unittest.TestCase):
    def test_waits_for_both_and_publishes_only_the_new_quarter(self):
        import psycopg
        from psycopg import sql

        stats_sql = (ROOT / "infra/server/dong_industry_stats.sql").read_text(encoding="utf-8")
        with (psycopg.connect(os.environ["DONG_INDUSTRY_REFRESH_TEST_DSN"], autocommit=True) as db,
              db.transaction(force_rollback=True)):
            db.execute("CREATE SCHEMA dong_raw")
            for role in ("dashboard", "collector"):
                if not db.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
                    db.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
            db.execute(sql.SQL("REVOKE TEMPORARY ON DATABASE {} FROM PUBLIC")
                       .format(sql.Identifier(db.info.dbname)))
            for service, table in ((SALES, "sales"), (STORES, "stores")):
                fields = sql.SQL(", ").join(sql.SQL("{} text").format(sql.Identifier(col)) for col in FIELDS[service].values())
                db.execute(sql.SQL("CREATE TABLE {} ({})").format(sql.Identifier("dong_raw", table + "_2026"), fields))
                db.execute(sql.SQL("CREATE TABLE {} (LIKE {})").format(sql.Identifier("dong_raw", table),
                                                                      sql.Identifier("dong_raw", table + "_2026")))
            db.execute('ALTER TABLE dong_raw.stores RENAME COLUMN "전체_점포_수" TO "유사_업종_점포_수"')
            db.execute("CREATE TABLE dong_raw.dong_codes (dong_code text, base_month text)")
            db.execute('INSERT INTO dong_raw.sales ("기준_년분기_코드", "행정동_코드", "서비스_업종_코드", "당월_매출_금액") '
                       "VALUES ('20253', '11110515', 'CS100010', '200')")
            db.execute('INSERT INTO dong_raw.sales_2026 ("기준_년분기_코드", "행정동_코드", "서비스_업종_코드", "당월_매출_금액") '
                       "VALUES ('20262', '11110515', 'CS100010', '100')")
            db.execute(stats_sql)
            db.execute("DROP TABLE industry_window, source_sales, source_stores, next_industry_quarter")
            db.execute((ROOT / "infra/server/dong_industry_refresh.sql").read_text(encoding="utf-8"))
            old = db.execute("SELECT md5(string_agg(to_jsonb(q)::text, ',' ORDER BY quarter, dong_code, industry)) "
                             "FROM dong_stats.industry_quarter q WHERE quarter < 20263").fetchone()[0]
            calls = []
            both_available = False

            def fetch(key, service, quarter, first, last):
                calls.append((service, quarter, first, last))
                if service == STORES and not both_available:
                    return {"RESULT": {"CODE": "INFO-200"}}
                return response(service, [source_row(service, quarter)], first, last)

            db.execute("SET LOCAL ROLE collector")
            with contextlib.redirect_stdout(io.StringIO()):
                refresh(db, "test", date(2026, 11, 22), stats_sql, fetch)
                self.assertEqual(calls, [(SALES, 20263, 1, 1), (STORES, 20263, 1, 1)])
                self.assertEqual(db.execute("SELECT max(quarter) FROM dong_stats.industry_quarter").fetchone()[0], 20262)
                self.assertEqual(db.execute("SELECT count(*) FROM dong_raw.sales_2026").fetchone()[0], 1)
                both_available = True
                refresh(db, "test", date(2026, 11, 22), stats_sql, fetch)
                refresh(db, "test", date(2026, 11, 22), stats_sql, fetch)
            db.execute("RESET ROLE")

            self.assertEqual(db.execute("SELECT sales, sales_yoy, total_stores FROM dong_stats.industry_quarter "
                                        "WHERE quarter = 20263 AND dong_code = '11110515'").fetchone(), (300, 50, 15))
            self.assertEqual(db.execute("SELECT quarter, sales_rows, store_rows, published_rows "
                                        "FROM dong_stats.industry_quarter_refresh").fetchall(), [(20263, 1, 1, 1)])
            self.assertEqual(db.execute("SELECT md5(string_agg(to_jsonb(q)::text, ',' ORDER BY quarter, dong_code, industry)) "
                                        "FROM dong_stats.industry_quarter q WHERE quarter < 20263").fetchone()[0], old)
