"""PostgreSQL에서 운영 적재 SQL을 합성 원천으로 확인한다."""

import json
import os
import subprocess
import unittest
from pathlib import Path
from uuid import uuid4

import psycopg


LOAD_SQL = Path(__file__).resolve().parents[2] / "infra/server/dong_industry_stats.sql"

FIXTURE = """
CREATE TEMP TABLE sales (
    "행정동_코드" text, "기준_년분기_코드" text, "서비스_업종_코드" text,
    "서비스_업종_코드_명" text, "당월_매출_금액" bigint, "당월_매출_건수" bigint
);
CREATE TEMP TABLE sales_2026 (LIKE sales);
CREATE TEMP TABLE stores (
    "행정동_코드" text, "기준_년분기_코드" text, "서비스_업종_코드" text,
    "서비스_업종_코드_명" text, "유사_업종_점포_수" bigint, "개업_율" integer,
    "개업_점포_수" bigint, "폐업_률" integer, "폐업_점포_수" bigint, "프랜차이즈_점포_수" bigint
);
CREATE TEMP TABLE stores_2026 (LIKE stores);
ALTER TABLE stores_2026 RENAME COLUMN "유사_업종_점포_수" TO "전체_점포_수";
CREATE TEMP TABLE dong_codes (dong_code text, base_month text);
INSERT INTO dong_codes VALUES ('D', '202610');

INSERT INTO sales VALUES
    ('A', '20251', 'coffee', '커피', 0, 0),
    ('A', '20254', 'coffee', '커피', 5, 1);
INSERT INTO sales_2026 VALUES
    ('A', '20261', 'coffee', '커피', 100, 5),
    ('B', '20261', 'coffee', '커피', 100, 10),
    ('C', '20261', 'coffee', '커피', 300, 0),
    ('A', '20261', 'other', '다른 업종', 200, 5);
INSERT INTO stores VALUES ('A', '20251', 'coffee', '커피', 10, 0, 0, 10, 1, 0);
INSERT INTO stores_2026 VALUES
    ('A', '20261', 'coffee', '커피', 9, 11, 1, 0, 0, 0),
    ('B', '20261', 'coffee', '커피', 10, 20, 1, 0, 0, 1),
    ('C', '20261', 'coffee', '커피', 0, 0, 1, 0, 0, 0);
"""


def fixture_query():
    schema = f"dong_stats_fixture_{uuid4().hex}"
    load = (LOAD_SQL.read_text(encoding="utf-8")
            .replace("dong_raw.", "pg_temp.")
            .replace("dong_stats", schema)
            .replace("TO dashboard;", "TO CURRENT_USER;"))
    # 임시 입력과 결과 스키마는 연결 종료 시 롤백한다.
    return f"""
    {FIXTURE}
    {load}
    UPDATE {schema}.industry_quarter SET loaded_at = '2000-01-01T00:00:00Z';
    UPDATE {schema}.industry_display_items SET visible = 'A' = ANY(presets);
    DROP TABLE industry_window, source_sales, source_stores, next_industry_quarter;
    {load}
    SELECT json_build_object(
        'rows', (SELECT json_object_agg(dong_code, to_jsonb(q))
                 FROM {schema}.industry_quarter q WHERE quarter = 20261 AND industry = 'coffee'),
        'other_percentile', (SELECT sales_percentile FROM {schema}.industry_quarter
                             WHERE quarter = 20261 AND industry = 'other' AND dong_code = 'A'),
        'timestamps_preserved', (SELECT bool_and(loaded_at = '2000-01-01T00:00:00Z')
                                 FROM {schema}.industry_quarter),
        'visible', (SELECT json_agg(metric_key ORDER BY display_order)
                    FROM {schema}.industry_display_items WHERE visible)
    );
    """


class DongIndustryStatsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dsn = os.environ.get("DONG_STATS_TEST_DSN")
        if dsn:
            with psycopg.connect(dsn) as conn:
                result = conn.execute(fixture_query())
                while result.nextset():
                    pass
                cls.result = result.fetchone()[0]
                conn.rollback()
        elif os.environ.get("DONG_STATS_TEST_SSH") == "1":
            cmd = [
                "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=7",
                "-o", "StrictHostKeyChecking=yes", "data@100.120.80.79",
                "cd ~/.local/share/trading-area-project/infra/server && docker compose exec -T db "
                "psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d trading -f -",
            ]
            query = f"BEGIN;\n{fixture_query()}\nROLLBACK;"
            reply = subprocess.run(cmd, input=query.encode(), stdout=subprocess.PIPE, check=True)
            cls.result = json.loads(reply.stdout.decode().strip().splitlines()[-1])
        else:
            raise unittest.SkipTest("DONG_STATS_TEST_DSN 또는 DONG_STATS_TEST_SSH가 필요합니다.")

    def test_percentile_ties_exclude_null_and_other_industries(self):
        rows = self.result["rows"]
        self.assertAlmostEqual(rows["A"]["sales_percentile"], 100 / 3)
        self.assertAlmostEqual(rows["B"]["sales_percentile"], 100 / 3)
        self.assertAlmostEqual(rows["C"]["sales_percentile"], 250 / 3)
        self.assertIsNone(rows["D"]["sales_percentile"])
        self.assertEqual(rows["D"]["value_missing_reasons"]["sales"], "missing_sales_row")
        self.assertEqual(self.result["other_percentile"], 50)

    def test_yoy_missing_and_percentage_points(self):
        rows = self.result["rows"]
        self.assertEqual(rows["A"]["opening_rate_yoy"], 11)
        self.assertEqual(rows["A"]["closing_rate_yoy"], -10)
        self.assertIsNone(rows["A"]["sales_yoy"])
        self.assertEqual(rows["A"]["yoy_missing_reasons"]["sales"], "prior_value_nonpositive")
        self.assertIsNone(rows["B"]["sales_yoy"])
        self.assertEqual(rows["B"]["yoy_missing_reasons"]["sales"], "prior_value_missing")
        self.assertEqual(rows["C"]["value_missing_reasons"]["per_transaction"], "nonpositive_transactions")

    def test_small_denominator_and_unverifiable_rates(self):
        rows = self.result["rows"]
        self.assertIs(rows["A"]["small_denominator"], True)
        self.assertIs(rows["B"]["small_denominator"], False)
        self.assertIs(rows["C"]["small_denominator"], True)
        self.assertIsNone(rows["D"]["small_denominator"])
        self.assertIsNone(rows["B"]["opening_rate"])
        self.assertEqual(rows["B"]["value_missing_reasons"]["opening_rate"], "rate_mismatch")
        self.assertEqual(rows["C"]["value_missing_reasons"]["opening_rate"], "nonpositive_stores")

    def test_reload_preserves_timestamps_and_display_settings(self):
        self.assertIs(self.result["timestamps_preserved"], True)
        self.assertEqual(self.result["visible"], ["sales", "total_stores"])
