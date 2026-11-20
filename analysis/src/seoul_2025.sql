\pset format csv
\pset null 'NA'

BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '2min';
SET LOCAL TIME ZONE 'Asia/Seoul';

\echo [sources]
SELECT current_setting('server_version') AS postgres_version,
       current_timestamp AS queried_at_kst,
       obj_description('seoul_2025.sales'::regclass) AS sales_source,
       obj_description('seoul_2025.stores'::regclass) AS stores_source;

\echo [living_population_sources]
SELECT kind, count(*) AS files, sum(row_count) AS original_rows,
       min(verified_at) AS first_verified_kst, max(verified_at) AS last_verified_kst,
       md5(string_agg(month || ':' || sha256, ',' ORDER BY month)) AS file_list_md5
FROM seoul_2025.living_file
WHERE month BETWEEN '202501' AND '202512'
GROUP BY kind
ORDER BY kind;

\echo [quarterly_coverage]
WITH sales_keys AS (
    SELECT 기준_년분기_코드 AS quarter, 상권_구분_코드 AS area_type,
           상권_코드 AS area, 서비스_업종_코드 AS industry, count(*) AS rows_per_key
    FROM seoul_2025.sales
    WHERE 기준_년분기_코드 IN ('20251', '20252', '20253', '20254')
    GROUP BY 1, 2, 3, 4
), store_keys AS (
    SELECT stdr_yyqu_cd AS quarter, trdar_se_cd AS area_type,
           trdar_cd AS area, svc_induty_cd AS industry, count(*) AS rows_per_key
    FROM seoul_2025.stores
    WHERE stdr_yyqu_cd IN ('20251', '20252', '20253', '20254')
    GROUP BY 1, 2, 3, 4
)
SELECT quarter, sum(sales_keys.rows_per_key) AS sales_rows,
       sum(store_keys.rows_per_key) AS store_rows,
       count(*) FILTER (WHERE sales_keys.rows_per_key > 1) AS sales_duplicate_keys,
       count(*) FILTER (WHERE store_keys.rows_per_key > 1) AS store_duplicate_keys,
       count(*) FILTER (WHERE sales_keys.rows_per_key IS NULL) AS store_only_keys,
       count(*) FILTER (WHERE store_keys.rows_per_key IS NULL) AS sales_only_keys,
       count(*) FILTER (WHERE sales_keys.rows_per_key = 1
                          AND store_keys.rows_per_key = 1) AS one_to_one_keys
FROM sales_keys FULL JOIN store_keys USING (quarter, area_type, area, industry)
GROUP BY quarter
ORDER BY quarter;

\echo [coffee_alley_quartiles_and_candidates]
-- 각 지표는 원천별로 계산하고 동일 분기·상권 유형·업종으로 참조 범위를 제한한다.
WITH metrics AS (
    SELECT 기준_년분기_코드 AS quarter, 상권_코드 AS area, metric, value
    FROM seoul_2025.sales
    CROSS JOIN LATERAL (VALUES
        ('01_sales_won', 당월_매출_금액::numeric),
        ('02_transactions', 당월_매출_건수::numeric)
    ) AS measures(metric, value)
    WHERE 기준_년분기_코드 IN ('20251', '20252', '20253', '20254')
      AND 상권_구분_코드 = 'A' AND 서비스_업종_코드 = 'CS100010'
    UNION ALL
    SELECT stdr_yyqu_cd, trdar_cd, metric, value
    FROM seoul_2025.stores
    CROSS JOIN LATERAL (VALUES
        ('03_total_stores', similr_induty_stor_co::numeric),
        ('04_franchise_share_pct', 100.0 * frc_stor_co / nullif(similr_induty_stor_co, 0))
    ) AS measures(metric, value)
    WHERE stdr_yyqu_cd IN ('20251', '20252', '20253', '20254')
      AND trdar_se_cd = 'A' AND svc_induty_cd = 'CS100010'
), observations AS (
    SELECT quarter, metric, area, count(*) AS rows_per_area,
           CASE WHEN count(*) = 1 AND min(value) >= 0
                  AND (metric <> '04_franchise_share_pct' OR min(value) <= 100)
                THEN min(value) END AS value
    FROM metrics
    GROUP BY quarter, metric, area
)
SELECT quarter, metric, count(*) AS source_areas, count(value) AS valid_areas,
       count(*) FILTER (WHERE rows_per_area > 1) AS duplicate_areas,
       round(percentile_disc(0.25) WITHIN GROUP (ORDER BY value), 2) AS p25,
       round(percentile_disc(0.50) WITHIN GROUP (ORDER BY value), 2) AS p50,
       round(percentile_disc(0.75) WITHIN GROUP (ORDER BY value), 2) AS p75,
       round(max(value) FILTER (WHERE area = '3110002'), 2) AS dongnimmun,
       round(max(value) FILTER (WHERE area = '3110003'), 2) AS segeomjeong
FROM observations
GROUP BY quarter, metric
ORDER BY quarter, metric;

\echo [living_population_coverage]
WITH by_day AS (
    SELECT kind, day, count(*) AS rows, count(population) AS valid_rows,
           count(*) FILTER (WHERE population < 0 OR hour NOT BETWEEN 0 AND 23) AS invalid_rows
    FROM seoul_2025.living_population
    WHERE day >= DATE '2025-01-01' AND day < DATE '2026-01-01'
    GROUP BY kind, day
), calendar AS (
    SELECT DATE '2025-01-01' + n AS day FROM generate_series(0, 364) AS days(n)
), kinds AS (
    SELECT DISTINCT kind FROM seoul_2025.living_file
    WHERE month BETWEEN '202501' AND '202512'
)
SELECT kinds.kind, sum(by_day.rows) AS source_rows,
       sum(valid_rows) AS nonnull_rows, sum(invalid_rows) AS invalid_rows,
       count(by_day.day) AS observed_days,
       string_agg(calendar.day::text, ',' ORDER BY calendar.day)
           FILTER (WHERE by_day.day IS NULL) AS dates_without_any_data
FROM kinds CROSS JOIN calendar LEFT JOIN by_day
    ON by_day.day = calendar.day AND by_day.kind = kinds.kind
GROUP BY kinds.kind ORDER BY kinds.kind;

\echo [living_population_by_hour]
-- 같은 행정동·인구 유형·한국 시각끼리 비교한다. 공휴일은 달력 요일대로 분류한다.
WITH dong_hours AS (
    SELECT kind, dong, hour,
           avg(population) FILTER (WHERE extract(isodow FROM day) <= 5) AS weekday_mean,
           avg(population) FILTER (WHERE extract(isodow FROM day) >= 6) AS weekend_mean,
           count(*) FILTER (WHERE extract(isodow FROM day) <= 5) AS weekday_observed_days,
           count(*) FILTER (WHERE extract(isodow FROM day) >= 6) AS weekend_observed_days
    FROM seoul_2025.living_population
    WHERE day >= DATE '2025-01-01' AND day < DATE '2026-01-01'
      AND hour BETWEEN 0 AND 23 AND population >= 0
    GROUP BY kind, dong, hour
), calendar AS (
    SELECT count(*) FILTER (WHERE extract(isodow FROM day) <= 5) AS weekday_days,
           count(*) FILTER (WHERE extract(isodow FROM day) >= 6) AS weekend_days
    FROM (SELECT DATE '2025-01-01' + n AS day FROM generate_series(0, 364) AS days(n)) AS dates
)
SELECT kind, hour, count(*) AS observed_dongs,
       count(*) FILTER (WHERE weekday_mean IS NOT NULL AND weekend_mean IS NOT NULL) AS paired_dongs,
       min(weekday_observed_days) AS weekday_days_min, max(weekday_observed_days) AS weekday_days_max,
       min(weekend_observed_days) AS weekend_days_min, max(weekend_observed_days) AS weekend_days_max,
       calendar.weekday_days, calendar.weekend_days,
       count(*) FILTER (WHERE weekday_mean > weekend_mean) AS higher_on_weekdays,
       count(*) FILTER (WHERE weekday_mean < weekend_mean) AS higher_on_weekends,
       round(percentile_disc(0.5) WITHIN GROUP (ORDER BY weekday_mean), 1) AS weekday_median_people,
       round(percentile_disc(0.5) WITHIN GROUP (ORDER BY weekend_mean), 1) AS weekend_median_people,
       round(percentile_disc(0.5) WITHIN GROUP (ORDER BY weekday_mean - weekend_mean), 1) AS paired_median_difference
FROM dong_hours CROSS JOIN calendar
GROUP BY kind, hour, calendar.weekday_days, calendar.weekend_days
ORDER BY kind, hour;

COMMIT;
