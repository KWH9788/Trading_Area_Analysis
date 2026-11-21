BEGIN READ ONLY;
SELECT now() AT TIME ZONE 'Asia/Seoul' AS queried_at_kst,
       source, row_count, first_period, last_period, dongs
FROM (
    SELECT 'sales' AS source, count(*) AS row_count,
           min("기준_년분기_코드") AS first_period, max("기준_년분기_코드") AS last_period,
           count(DISTINCT "행정동_코드") AS dongs FROM dong_raw.sales
    UNION ALL
    SELECT 'sales_2026', count(*), min("기준_년분기_코드"), max("기준_년분기_코드"),
           count(DISTINCT "행정동_코드") FROM dong_raw.sales_2026
    UNION ALL
    SELECT 'stores', count(*), min("기준_년분기_코드"), max("기준_년분기_코드"),
           count(DISTINCT "행정동_코드") FROM dong_raw.stores
    UNION ALL
    SELECT 'stores_2026', count(*), min("기준_년분기_코드"), max("기준_년분기_코드"),
           count(DISTINCT "행정동_코드") FROM dong_raw.stores_2026
    UNION ALL
    SELECT 'population_250m', count(*), min("일자"), max("일자"),
           count(DISTINCT btrim("행정동코드")) FROM dong_raw.population_250m
    UNION ALL
    SELECT 'domestic_population_all', count(*), min("기준일ID"), max("기준일ID"),
           count(DISTINCT btrim("행정동코드")) FROM dong_raw.domestic_population_all
    UNION ALL
    SELECT 'dong_codes', count(*), min(base_month), max(base_month),
           count(DISTINCT dong_code) FROM dong_raw.dong_codes
    UNION ALL
    SELECT 'dong_boundaries', count(*), min(catalog_updated)::text, max(catalog_updated)::text,
           count(DISTINCT dong_code) FROM dong_raw.dong_boundaries
) AS sources
ORDER BY source;
COMMIT;
