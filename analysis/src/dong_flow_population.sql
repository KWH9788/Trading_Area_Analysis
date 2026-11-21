BEGIN READ ONLY;
WITH last_day AS (
    SELECT to_date(max("일자"), 'YYYYMMDD') AS value FROM dong_raw.population_250m
)
SELECT to_date(p."일자", 'YYYYMMDD') AS date, p."시간"::integer AS hour,
       btrim(p."행정동코드") AS dong_code, p."생활인구합계" AS total,
       p."남자 0~9세", p."남자 10~14세", p."남자 15~19세", p."남자 20~24세",
       p."남자 25~29세", p."남자 30~34세", p."남자 35~39세", p."남자 40~44세",
       p."남자 45~49세", p."남자 50~54세", p."남자 55~59세", p."남자 60~64세",
       p."남자 65~69세", p."남자 70세 이상",
       p."여자 0~9세", p."여자 10~14세", p."여자 15~19세", p."여자 20~24세",
       p."여자 25~29세", p."여자 30~34세", p."여자 35~39세", p."여자 40~44세",
       p."여자 45~49세", p."여자 50~54세", p."여자 55~59세", p."여자 60~64세",
       p."여자 65~69세", p."여자 70세 이상"
FROM dong_raw.population_250m p CROSS JOIN last_day
WHERE p."일자" BETWEEN to_char(value - 55, 'YYYYMMDD') AND to_char(value, 'YYYYMMDD')
ORDER BY date, hour, dong_code;
COMMIT;
