BEGIN READ ONLY;
SELECT c.base_month, dong_code, c.district_name, c.dong_name, c.source_sha256,
       b.catalog_updated AS boundary_date, b.source_epsg, b.source_sha256 AS boundary_sha256
FROM dong_raw.dong_codes c FULL JOIN dong_raw.dong_boundaries b USING (dong_code)
ORDER BY c.base_month, dong_code;
COMMIT;
