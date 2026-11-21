BEGIN READ ONLY;
WITH sales_rows AS (
    SELECT "기준_년분기_코드", "행정동_코드", "서비스_업종_코드", "당월_매출_금액", "당월_매출_건수"
    FROM dong_raw.sales
    UNION ALL
    SELECT "기준_년분기_코드", "행정동_코드", "서비스_업종_코드", "당월_매출_금액", "당월_매출_건수"
    FROM dong_raw.sales_2026
), store_rows AS (
    SELECT "기준_년분기_코드", "행정동_코드", "서비스_업종_코드",
           "유사_업종_점포_수" AS total_stores, "점포_수" AS ordinary_stores,
           "개업_율", "개업_점포_수", "폐업_률", "폐업_점포_수", "프랜차이즈_점포_수"
    FROM dong_raw.stores
    UNION ALL
    SELECT "기준_년분기_코드", "행정동_코드", "서비스_업종_코드", "전체_점포_수", "일반_점포_수",
           "개업_율", "개업_점포_수", "폐업_률", "폐업_점포_수", "프랜차이즈_점포_수"
    FROM dong_raw.stores_2026
)
SELECT "기준_년분기_코드" AS quarter, "행정동_코드" AS dong_code, "서비스_업종_코드" AS industry,
       s."행정동_코드" IS NOT NULL AS sales_row, t."행정동_코드" IS NOT NULL AS store_row,
       "당월_매출_금액" AS sales, "당월_매출_건수" AS transactions, total_stores, ordinary_stores,
       "개업_율" AS opening_rate, "개업_점포_수" AS openings,
       "폐업_률" AS closing_rate, "폐업_점포_수" AS closings, "프랜차이즈_점포_수" AS franchises
FROM sales_rows s FULL JOIN store_rows t USING ("기준_년분기_코드", "행정동_코드", "서비스_업종_코드")
ORDER BY quarter, dong_code, industry;
COMMIT;
