BEGIN READ ONLY;
SELECT table_name, ordinal_position, column_name, data_type
FROM information_schema.columns
WHERE table_schema = 'dong_raw'
  AND table_name IN ('sales', 'stores', 'sales_2026', 'stores_2026',
                     'population_250m', 'domestic_population_all', 'dong_codes',
                     'dong_boundaries', 'files')
ORDER BY table_name, ordinal_position;
COMMIT;
