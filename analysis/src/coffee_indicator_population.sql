BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '1min';

-- A daily mean uses all three hours. Keep incomplete days in the denominator.
WITH calendar AS (
    SELECT day,
           to_char(day, 'YYYY') || extract(quarter FROM day)::integer AS quarter,
           CASE WHEN extract(isodow FROM day) <= 5 THEN 'weekday_lunch'
                ELSE 'weekend_daytime' END AS indicator
    FROM (SELECT DATE '2025-01-01' + n AS day FROM generate_series(0, 364) AS days(n)) AS dates
), dongs AS (
    SELECT DISTINCT dong FROM seoul_2025.living_population_domestic
    WHERE day >= DATE '2025-01-01' AND day < DATE '2026-01-01'
), daily AS (
    SELECT day, dong, avg(population) AS mean_people
    FROM seoul_2025.living_population_domestic JOIN calendar USING (day)
    WHERE population >= 0
      AND ((indicator = 'weekday_lunch' AND hour BETWEEN 11 AND 13)
           OR (indicator = 'weekend_daytime' AND hour BETWEEN 13 AND 15))
    GROUP BY day, dong HAVING count(*) = 3
), source AS (
    SELECT md5(string_agg(month || ':' || sha256, ',' ORDER BY month)) AS file_list_md5
    FROM seoul_2025.living_file WHERE kind = 'domestic' AND month BETWEEN '202501' AND '202512'
)
SELECT quarter, dong, indicator, count(*) AS expected_days,
       count(mean_people) AS observed_days, avg(mean_people) AS mean_people,
       file_list_md5
FROM calendar CROSS JOIN dongs CROSS JOIN source LEFT JOIN daily USING (day, dong)
GROUP BY quarter, dong, indicator, file_list_md5
ORDER BY quarter, dong, indicator;

COMMIT;
