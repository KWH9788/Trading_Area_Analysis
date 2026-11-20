CREATE VIEW seoul_2025.living_population AS
SELECT kind, day, hour, dong, population, missing_reason
FROM seoul_2025.living_population_domestic
UNION ALL
SELECT kind, day, hour, dong, population, missing_reason
FROM seoul_2025.living_population_foreign;

GRANT SELECT ON seoul_2025.living_population TO dashboard;
