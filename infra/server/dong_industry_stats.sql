-- psql -1로 실행한다. 이 작업의 재적재를 직렬화하고 원천에는 읽기만 수행한다.
SELECT pg_advisory_xact_lock(hashtextextended('dong_stats.industry_quarter', 0));

CREATE SCHEMA IF NOT EXISTS dong_stats;

CREATE TABLE IF NOT EXISTS dong_stats.industry_quarter (
    dong_code text NOT NULL,
    quarter integer NOT NULL,
    industry text NOT NULL,
    industry_name text NOT NULL,
    openings bigint,
    closings bigint,
    small_denominator boolean,
    sales_source text,
    stores_source text,
    sales bigint,
    transactions bigint,
    total_stores bigint,
    opening_rate numeric,
    closing_rate numeric,
    per_transaction numeric,
    franchises bigint,
    sales_yoy numeric,
    sales_percentile numeric,
    transactions_yoy numeric,
    transactions_percentile numeric,
    total_stores_yoy numeric,
    total_stores_percentile numeric,
    opening_rate_yoy numeric,
    opening_rate_percentile numeric,
    closing_rate_yoy numeric,
    closing_rate_percentile numeric,
    per_transaction_yoy numeric,
    per_transaction_percentile numeric,
    franchises_yoy numeric,
    franchises_percentile numeric,
    value_missing_reasons jsonb NOT NULL,
    yoy_missing_reasons jsonb NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (dong_code, quarter, industry)
);

CREATE TABLE IF NOT EXISTS dong_stats.industry_display_items (
    metric_key text PRIMARY KEY,
    display_name text NOT NULL,
    unit text NOT NULL,
    display_order integer NOT NULL UNIQUE,
    visible boolean NOT NULL,
    presets text[] NOT NULL
);

-- 최초 B안을 적용하고 이후 재적재 시 운영 중 바꾼 표시 여부를 보존한다.
INSERT INTO dong_stats.industry_display_items
    (metric_key, display_name, unit, display_order, visible, presets)
VALUES
    ('sales', '추정매출', '원', 1, true, ARRAY['A', 'B', 'C']),
    ('transactions', '거래 건수', '건', 2, true, ARRAY['B', 'C']),
    ('total_stores', '점포 수', '개', 3, true, ARRAY['A', 'B', 'C']),
    ('opening_rate', '개업률', '%', 4, true, ARRAY['B', 'C']),
    ('closing_rate', '폐업률', '%', 5, true, ARRAY['B', 'C']),
    ('per_transaction', '건당 추정매출', '원/건', 6, false, ARRAY['C']),
    ('franchises', '프랜차이즈 점포 수', '개', 7, false, ARRAY['C'])
ON CONFLICT (metric_key) DO NOTHING;

-- BEGIN QUARTER CALCULATION
CREATE TEMP TABLE industry_window ON COMMIT DROP AS
WITH requested AS (
    SELECT nullif(current_setting('trading.industry_refresh_quarter', true), '')::integer AS quarter
), available AS (
    SELECT "기준_년분기_코드"::integer AS quarter FROM dong_raw.sales_2026
    INTERSECT
    SELECT "기준_년분기_코드"::integer FROM dong_raw.stores_2026
)
SELECT requested.quarter AS target, coalesce(requested.quarter, greatest(20262, max(available.quarter))) AS last_quarter
FROM requested LEFT JOIN available ON requested.quarter IS NULL
GROUP BY requested.quarter;

-- dong_flow_quarters.sql의 원천 열 대응과 동·분기·업종 키를 사용한다.
CREATE TEMP TABLE source_sales ON COMMIT DROP AS
WITH sales_rows AS (
    SELECT "행정동_코드", "기준_년분기_코드", "서비스_업종_코드", "서비스_업종_코드_명",
           "당월_매출_금액", "당월_매출_건수", 'dong_raw.sales' AS source
    FROM dong_raw.sales
    UNION ALL
    SELECT "행정동_코드", "기준_년분기_코드", "서비스_업종_코드", "서비스_업종_코드_명",
           "당월_매출_금액", "당월_매출_건수", 'dong_raw.sales_2026'
    FROM dong_raw.sales_2026
)
SELECT "행정동_코드"::text AS dong_code, "기준_년분기_코드"::integer AS quarter,
       "서비스_업종_코드"::text AS industry, "서비스_업종_코드_명" AS industry_name,
       "당월_매출_금액"::bigint AS sales, "당월_매출_건수"::bigint AS transactions, source
FROM sales_rows
WHERE "기준_년분기_코드"::integer BETWEEN 20221 AND (SELECT last_quarter FROM industry_window)
  AND "기준_년분기_코드"::integer % 10 BETWEEN 1 AND 4;

CREATE TEMP TABLE source_stores ON COMMIT DROP AS
WITH store_rows AS (
    SELECT "행정동_코드", "기준_년분기_코드", "서비스_업종_코드", "서비스_업종_코드_명",
           "유사_업종_점포_수" AS total_stores, "개업_율", "개업_점포_수", "폐업_률",
           "폐업_점포_수", "프랜차이즈_점포_수", 'dong_raw.stores' AS source
    FROM dong_raw.stores
    UNION ALL
    SELECT "행정동_코드", "기준_년분기_코드", "서비스_업종_코드", "서비스_업종_코드_명",
           "전체_점포_수", "개업_율", "개업_점포_수", "폐업_률",
           "폐업_점포_수", "프랜차이즈_점포_수", 'dong_raw.stores_2026'
    FROM dong_raw.stores_2026
)
SELECT "행정동_코드"::text AS dong_code, "기준_년분기_코드"::integer AS quarter,
       "서비스_업종_코드"::text AS industry, "서비스_업종_코드_명" AS industry_name,
       total_stores::bigint, "개업_율"::numeric AS opening_rate, "개업_점포_수"::bigint AS openings,
       "폐업_률"::numeric AS closing_rate, "폐업_점포_수"::bigint AS closings,
       "프랜차이즈_점포_수"::bigint AS franchises, source
FROM store_rows
WHERE "기준_년분기_코드"::integer BETWEEN 20221 AND (SELECT last_quarter FROM industry_window)
  AND "기준_년분기_코드"::integer % 10 BETWEEN 1 AND 4;

ALTER TABLE source_sales ADD PRIMARY KEY (dong_code, quarter, industry);
ALTER TABLE source_stores ADD PRIMARY KEY (dong_code, quarter, industry);
ANALYZE source_sales;
ANALYZE source_stores;

CREATE TEMP TABLE next_industry_quarter ON COMMIT DROP AS
WITH quarters AS (
    SELECT year * 10 + quarter AS quarter
    FROM industry_window
    CROSS JOIN generate_series(coalesce((target - 10) / 10, 2022), last_quarter / 10) AS year
    CROSS JOIN generate_series(1, 4) AS quarter
    WHERE year * 10 + quarter BETWEEN coalesce(target - 10, 20221) AND last_quarter
), dongs AS (
    SELECT dong_code FROM source_sales
    UNION SELECT dong_code FROM source_stores
    UNION SELECT dong_code FROM dong_raw.dong_codes WHERE base_month = '202610'
), industry_names AS (
    SELECT quarter, industry, max(nullif(industry_name, '')) AS industry_name
    FROM (
        SELECT quarter, industry, industry_name FROM source_sales
        UNION ALL
        SELECT quarter, industry, industry_name FROM source_stores
    ) names
    GROUP BY quarter, industry
), industries AS (
    SELECT DISTINCT ON (industry) industry, industry_name
    FROM industry_names
    ORDER BY industry, (industry_name IS NULL), quarter DESC
), panel AS (
    SELECT d.dong_code, q.quarter, i.industry,
           coalesce(n.industry_name, i.industry_name, i.industry) AS industry_name,
           s.source AS sales_source, t.source AS stores_source,
           s.sales, s.transactions, t.total_stores, t.openings, t.closings, t.franchises,
           t.opening_rate, t.closing_rate, t.total_stores < 10 AS small_denominator
    FROM dongs d CROSS JOIN quarters q CROSS JOIN industries i
    LEFT JOIN industry_names n USING (quarter, industry)
    LEFT JOIN source_sales s USING (dong_code, quarter, industry)
    LEFT JOIN source_stores t USING (dong_code, quarter, industry)
), metric_inputs AS (
    SELECT p.dong_code, p.quarter, p.industry, m.metric_key, m.raw_value, m.missing_reason
    FROM panel p
    CROSS JOIN LATERAL (
        VALUES
            ('sales', p.sales::numeric, CASE
                WHEN p.sales_source IS NULL THEN 'missing_sales_row'
                WHEN p.sales IS NULL THEN 'missing_source_value' END),
            ('transactions', p.transactions, CASE
                WHEN p.sales_source IS NULL THEN 'missing_sales_row'
                WHEN p.transactions IS NULL THEN 'missing_source_value' END),
            ('total_stores', p.total_stores, CASE
                WHEN p.stores_source IS NULL THEN 'missing_stores_row'
                WHEN p.total_stores IS NULL THEN 'missing_source_value' END),
            ('per_transaction', p.sales::numeric / nullif(p.transactions, 0), CASE
                WHEN p.sales_source IS NULL THEN 'missing_sales_row'
                WHEN p.sales IS NULL OR p.transactions IS NULL THEN 'missing_source_value'
                WHEN p.transactions <= 0 THEN 'nonpositive_transactions' END),
            ('franchises', p.franchises, CASE
                WHEN p.stores_source IS NULL THEN 'missing_stores_row'
                WHEN p.franchises IS NULL THEN 'missing_source_value' END)
        UNION ALL
        -- DF-A4의 공표율 검산을 통과한 값만 사용한다.
        SELECT rate.metric_key, rate.published_rate, CASE
            WHEN p.stores_source IS NULL THEN 'missing_stores_row'
            WHEN p.total_stores IS NULL OR rate.events IS NULL OR rate.published_rate IS NULL
                THEN 'missing_source_value'
            WHEN p.total_stores <= 0 THEN 'nonpositive_stores'
            WHEN rate.published_rate <> round(round(100 * rate.events::numeric / p.total_stores, 1))
                THEN 'rate_mismatch'
        END
        FROM (VALUES ('opening_rate', p.opening_rate, p.openings),
                     ('closing_rate', p.closing_rate, p.closings))
             AS rate(metric_key, published_rate, events)
    ) m(metric_key, raw_value, missing_reason)
), metric_values AS (
    SELECT dong_code, quarter, industry, metric_key, missing_reason,
           CASE WHEN missing_reason IS NULL THEN raw_value END AS value
    FROM metric_inputs
), ranked AS (
    SELECT *,
           CASE WHEN value IS NOT NULL THEN
               100 * (rank() OVER ordered + (count(value) OVER tied - 2) / 2.0)
                   / count(value) OVER peers
           END AS percentile
    FROM metric_values
    WINDOW peers AS (PARTITION BY quarter, industry, metric_key),
           ordered AS (peers ORDER BY value NULLS LAST),
           tied AS (PARTITION BY quarter, industry, metric_key, value)
), compared AS (
    SELECT *,
           lag(value, 4) OVER history AS prior_value,
           metric_key IN ('opening_rate', 'closing_rate') AS rate
    FROM ranked
    WINDOW history AS (PARTITION BY dong_code, industry, metric_key ORDER BY quarter)
), changes AS (
    SELECT *, CASE
        WHEN rate THEN value - prior_value
        WHEN prior_value > 0 THEN 100 * (value - prior_value) / prior_value
    END AS yoy, CASE
        WHEN value IS NULL THEN missing_reason
        WHEN quarter < 20231 THEN 'prior_out_of_range'
        WHEN prior_value IS NULL THEN 'prior_value_missing'
        WHEN NOT rate AND prior_value <= 0 THEN 'prior_value_nonpositive'
    END AS yoy_missing_reason
    FROM compared
), metrics AS (
    SELECT dong_code, quarter, industry,
           max(value) FILTER (WHERE metric_key = 'sales') AS sales,
           max(value) FILTER (WHERE metric_key = 'transactions') AS transactions,
           max(value) FILTER (WHERE metric_key = 'total_stores') AS total_stores,
           max(value) FILTER (WHERE metric_key = 'opening_rate') AS opening_rate,
           max(value) FILTER (WHERE metric_key = 'closing_rate') AS closing_rate,
           max(value) FILTER (WHERE metric_key = 'per_transaction') AS per_transaction,
           max(value) FILTER (WHERE metric_key = 'franchises') AS franchises,
           max(yoy) FILTER (WHERE metric_key = 'sales') AS sales_yoy,
           max(yoy) FILTER (WHERE metric_key = 'transactions') AS transactions_yoy,
           max(yoy) FILTER (WHERE metric_key = 'total_stores') AS total_stores_yoy,
           max(yoy) FILTER (WHERE metric_key = 'opening_rate') AS opening_rate_yoy,
           max(yoy) FILTER (WHERE metric_key = 'closing_rate') AS closing_rate_yoy,
           max(yoy) FILTER (WHERE metric_key = 'per_transaction') AS per_transaction_yoy,
           max(yoy) FILTER (WHERE metric_key = 'franchises') AS franchises_yoy,
           max(percentile) FILTER (WHERE metric_key = 'sales') AS sales_percentile,
           max(percentile) FILTER (WHERE metric_key = 'transactions') AS transactions_percentile,
           max(percentile) FILTER (WHERE metric_key = 'total_stores') AS total_stores_percentile,
           max(percentile) FILTER (WHERE metric_key = 'opening_rate') AS opening_rate_percentile,
           max(percentile) FILTER (WHERE metric_key = 'closing_rate') AS closing_rate_percentile,
           max(percentile) FILTER (WHERE metric_key = 'per_transaction') AS per_transaction_percentile,
           max(percentile) FILTER (WHERE metric_key = 'franchises') AS franchises_percentile,
           coalesce(jsonb_object_agg(metric_key, missing_reason)
                    FILTER (WHERE missing_reason IS NOT NULL), '{}'::jsonb) AS value_missing_reasons,
           coalesce(jsonb_object_agg(metric_key, yoy_missing_reason)
                    FILTER (WHERE yoy_missing_reason IS NOT NULL), '{}'::jsonb) AS yoy_missing_reasons
    FROM changes
    GROUP BY dong_code, quarter, industry
)
SELECT p.dong_code, p.quarter, p.industry, p.industry_name,
       p.openings, p.closings, p.small_denominator, p.sales_source, p.stores_source,
       m.sales::bigint, m.transactions::bigint, m.total_stores::bigint, m.opening_rate, m.closing_rate,
       m.per_transaction, m.franchises::bigint, m.sales_yoy, m.transactions_yoy, m.total_stores_yoy,
       m.opening_rate_yoy, m.closing_rate_yoy, m.per_transaction_yoy, m.franchises_yoy, m.sales_percentile,
       m.transactions_percentile, m.total_stores_percentile, m.opening_rate_percentile, m.closing_rate_percentile,
       m.per_transaction_percentile, m.franchises_percentile,
       m.value_missing_reasons
           || jsonb_strip_nulls(jsonb_build_object(
               'openings', CASE WHEN p.openings IS NULL THEN
                   CASE WHEN p.stores_source IS NULL THEN 'missing_stores_row' ELSE 'missing_source_value' END END,
               'closings', CASE WHEN p.closings IS NULL THEN
                   CASE WHEN p.stores_source IS NULL THEN 'missing_stores_row' ELSE 'missing_source_value' END END
           )) AS value_missing_reasons,
       m.yoy_missing_reasons
FROM panel p JOIN metrics m USING (dong_code, quarter, industry);

ALTER TABLE next_industry_quarter ADD PRIMARY KEY (dong_code, quarter, industry);
ANALYZE next_industry_quarter;

-- 값이 바뀐 키만 갱신해 같은 자료를 다시 적재하면 loaded_at도 보존된다.
INSERT INTO dong_stats.industry_quarter AS existing (
        dong_code, quarter, industry, industry_name, openings, closings, small_denominator, sales_source,
        stores_source, sales, transactions, total_stores, opening_rate, closing_rate, per_transaction, franchises,
        sales_yoy, transactions_yoy, total_stores_yoy, opening_rate_yoy, closing_rate_yoy, per_transaction_yoy,
        franchises_yoy, sales_percentile, transactions_percentile, total_stores_percentile,
        opening_rate_percentile, closing_rate_percentile, per_transaction_percentile, franchises_percentile,
        value_missing_reasons, yoy_missing_reasons
)
SELECT
        dong_code, quarter, industry, industry_name, openings, closings, small_denominator, sales_source,
        stores_source, sales, transactions, total_stores, opening_rate, closing_rate, per_transaction, franchises,
        sales_yoy, transactions_yoy, total_stores_yoy, opening_rate_yoy, closing_rate_yoy, per_transaction_yoy,
        franchises_yoy, sales_percentile, transactions_percentile, total_stores_percentile,
        opening_rate_percentile, closing_rate_percentile, per_transaction_percentile, franchises_percentile,
        value_missing_reasons, yoy_missing_reasons
FROM next_industry_quarter
-- END QUARTER INSERT SOURCE
ON CONFLICT (dong_code, quarter, industry) DO UPDATE SET (
        industry_name, openings, closings, small_denominator, sales_source, stores_source, sales, transactions,
        total_stores, opening_rate, closing_rate, per_transaction, franchises, sales_yoy, transactions_yoy,
        total_stores_yoy, opening_rate_yoy, closing_rate_yoy, per_transaction_yoy, franchises_yoy,
        sales_percentile, transactions_percentile, total_stores_percentile, opening_rate_percentile,
        closing_rate_percentile, per_transaction_percentile, franchises_percentile, value_missing_reasons,
        yoy_missing_reasons, loaded_at
) = (
        excluded.industry_name, excluded.openings, excluded.closings, excluded.small_denominator,
        excluded.sales_source, excluded.stores_source, excluded.sales, excluded.transactions,
        excluded.total_stores, excluded.opening_rate, excluded.closing_rate, excluded.per_transaction,
        excluded.franchises, excluded.sales_yoy, excluded.transactions_yoy, excluded.total_stores_yoy,
        excluded.opening_rate_yoy, excluded.closing_rate_yoy, excluded.per_transaction_yoy,
        excluded.franchises_yoy, excluded.sales_percentile, excluded.transactions_percentile,
        excluded.total_stores_percentile, excluded.opening_rate_percentile, excluded.closing_rate_percentile,
        excluded.per_transaction_percentile, excluded.franchises_percentile, excluded.value_missing_reasons,
        excluded.yoy_missing_reasons, excluded.loaded_at
)
WHERE ROW(
        existing.industry_name, existing.openings, existing.closings, existing.small_denominator,
        existing.sales_source, existing.stores_source, existing.sales, existing.transactions,
        existing.total_stores, existing.opening_rate, existing.closing_rate, existing.per_transaction,
        existing.franchises, existing.sales_yoy, existing.transactions_yoy, existing.total_stores_yoy,
        existing.opening_rate_yoy, existing.closing_rate_yoy, existing.per_transaction_yoy,
        existing.franchises_yoy, existing.sales_percentile, existing.transactions_percentile,
        existing.total_stores_percentile, existing.opening_rate_percentile, existing.closing_rate_percentile,
        existing.per_transaction_percentile, existing.franchises_percentile, existing.value_missing_reasons,
        existing.yoy_missing_reasons
) IS DISTINCT FROM ROW(
        excluded.industry_name, excluded.openings, excluded.closings, excluded.small_denominator,
        excluded.sales_source, excluded.stores_source, excluded.sales, excluded.transactions,
        excluded.total_stores, excluded.opening_rate, excluded.closing_rate, excluded.per_transaction,
        excluded.franchises, excluded.sales_yoy, excluded.transactions_yoy, excluded.total_stores_yoy,
        excluded.opening_rate_yoy, excluded.closing_rate_yoy, excluded.per_transaction_yoy,
        excluded.franchises_yoy, excluded.sales_percentile, excluded.transactions_percentile,
        excluded.total_stores_percentile, excluded.opening_rate_percentile, excluded.closing_rate_percentile,
        excluded.per_transaction_percentile, excluded.franchises_percentile, excluded.value_missing_reasons,
        excluded.yoy_missing_reasons
);

DELETE FROM dong_stats.industry_quarter existing
WHERE NOT EXISTS (
    SELECT 1 FROM next_industry_quarter incoming
    WHERE (incoming.dong_code, incoming.quarter, incoming.industry)
        = (existing.dong_code, existing.quarter, existing.industry)
);

GRANT USAGE ON SCHEMA dong_stats TO dashboard;
GRANT SELECT ON dong_stats.industry_quarter, dong_stats.industry_display_items TO dashboard;
