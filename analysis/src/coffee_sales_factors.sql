BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '30s';

WITH quarters(quarter) AS (
    VALUES ('20251'), ('20252'), ('20253'), ('20254')
), sales AS (
    SELECT 기준_년분기_코드 AS quarter, 상권_코드 AS area, count(*) AS source_rows,
           CASE WHEN count(*) = 1 THEN min(당월_매출_금액)::numeric END AS amount
    FROM seoul_2025.sales
    JOIN quarters ON quarter = 기준_년분기_코드
    WHERE 상권_구분_코드 = 'A' AND 서비스_업종_코드 = 'CS100010'
    GROUP BY 1, 2
), stores AS (
    SELECT stdr_yyqu_cd AS quarter, trdar_cd AS area, count(*) AS source_rows,
           CASE WHEN count(*) = 1 THEN min(similr_induty_stor_co)::numeric END AS total,
           CASE WHEN count(*) = 1 THEN min(frc_stor_co)::numeric END AS franchise
    FROM seoul_2025.stores
    JOIN quarters ON quarter = stdr_yyqu_cd
    WHERE trdar_se_cd = 'A' AND svc_induty_cd = 'CS100010'
    GROUP BY 1, 2
), areas AS (
    SELECT area FROM sales
    UNION
    SELECT area FROM stores
), levels AS (
    SELECT quarter, area,
           area IN ('3110002', '3110003') AS candidate,
           CASE
               WHEN sales.source_rows IS NULL THEN 'missing_row'
               WHEN sales.source_rows > 1 THEN 'duplicate_key'
               WHEN amount IS NULL THEN 'missing_value'
               WHEN amount < 0 THEN 'invalid_value'
               ELSE 'valid'
           END AS sales_status,
           CASE
               WHEN stores.source_rows IS NULL THEN 'missing_row'
               WHEN stores.source_rows > 1 THEN 'duplicate_key'
               WHEN total IS NULL THEN 'missing_value'
               WHEN total < 0 THEN 'invalid_value'
               ELSE 'valid'
           END AS stores_status,
           CASE
               WHEN total IS NULL OR total < 0 THEN 'unavailable_total'
               WHEN franchise IS NULL THEN 'missing_value'
               WHEN franchise < 0 OR franchise > total THEN 'invalid_value'
               WHEN total = 0 THEN 'zero_denominator'
               ELSE 'valid'
           END AS franchise_status,
           CASE WHEN amount >= 0 THEN amount END AS sales_won,
           CASE WHEN total >= 0 THEN total END AS store_count,
           CASE WHEN franchise BETWEEN 0 AND total THEN franchise END AS franchise_count
    FROM areas CROSS JOIN quarters
    LEFT JOIN sales USING (quarter, area)
    LEFT JOIN stores USING (quarter, area)
), shares AS (
    SELECT *, 100 * franchise_count / nullif(store_count, 0) AS franchise_share_pct
    FROM levels
), history AS (
    -- Window over the complete calendar so a missing quarter never shifts the lag.
    SELECT *,
           lag(sales_won) OVER area_quarters AS prior_sales_won,
           sales_won - lag(sales_won) OVER area_quarters AS sales_change_won,
           store_count - lag(store_count) OVER area_quarters AS store_change,
           franchise_share_pct - lag(franchise_share_pct) OVER area_quarters AS franchise_share_change_pp
    FROM shares
    WINDOW area_quarters AS (PARTITION BY area ORDER BY quarter)
), panel AS (
    SELECT quarter, area, candidate, sales_status, stores_status, franchise_status,
           sales_won, store_count, franchise_count, franchise_share_pct,
           prior_sales_won, sales_change_won,
           lag(sales_change_won) OVER area_quarters AS prior_sales_change_won,
           lag(store_change) OVER area_quarters AS prior_store_change,
           lag(franchise_share_change_pp) OVER area_quarters AS prior_franchise_share_change_pp
    FROM history
    WINDOW area_quarters AS (PARTITION BY area ORDER BY quarter)
)
\if :{?summary}
, comparable AS (
    SELECT quarter, prior_sales_won, sales_change_won, prior_sales_change_won,
           prior_store_change, prior_franchise_share_change_pp
    FROM panel
    WHERE quarter IN ('20253', '20254')
      AND sales_change_won IS NOT NULL AND prior_sales_change_won IS NOT NULL
), baselines AS (
    SELECT quarter, percentile_disc(0.5) WITHIN GROUP (ORDER BY prior_sales_won) AS sales_median_won
    FROM comparable GROUP BY quarter
), pairs AS (
    SELECT comparable.quarter, sales_median_won, factor, change_per_step, sales_change_won,
           prior_sales_change_won,
           CASE WHEN prior_sales_won <= sales_median_won THEN 'at_or_below_median'
                ELSE 'above_median' END AS baseline_sales
    FROM comparable JOIN baselines USING (quarter)
    CROSS JOIN LATERAL (VALUES
        ('stores_per_1', prior_store_change),
        ('franchise_share_per_10pp', prior_franchise_share_change_pp / 10)
    ) AS changes(factor, change_per_step)
    WHERE change_per_step IS NOT NULL
)
SELECT quarter, factor, coalesce(baseline_sales, 'all') AS baseline_group, sales_median_won,
       count(*) AS paired_areas, count(*) FILTER (WHERE change_per_step <> 0) AS changed_areas,
       round(regr_slope(sales_change_won, change_per_step)::numeric) AS slope_won_per_step,
       round(corr(sales_change_won, change_per_step)::numeric, 3) AS factor_correlation,
       round(corr(sales_change_won, prior_sales_change_won)::numeric, 3) AS prior_sales_correlation
FROM pairs
GROUP BY quarter, factor, sales_median_won, GROUPING SETS ((), (baseline_sales))
ORDER BY quarter, factor, baseline_group;
\else
SELECT * FROM panel ORDER BY area, quarter;
\endif

COMMIT;
