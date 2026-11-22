-- Apply in one transaction to the server with the historical files and existing industry statistics.
CREATE UNIQUE INDEX IF NOT EXISTS sales_2026_observation_key
    ON dong_raw.sales_2026 ("기준_년분기_코드", "행정동_코드", "서비스_업종_코드");
CREATE UNIQUE INDEX IF NOT EXISTS stores_2026_observation_key
    ON dong_raw.stores_2026 ("기준_년분기_코드", "행정동_코드", "서비스_업종_코드");

CREATE TABLE IF NOT EXISTS dong_stats.industry_quarter_refresh (
    quarter integer PRIMARY KEY,
    sales_rows integer NOT NULL CHECK (sales_rows > 0),
    store_rows integer NOT NULL CHECK (store_rows > 0),
    published_rows integer NOT NULL CHECK (published_rows > 0),
    collected_at timestamptz NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

GRANT USAGE ON SCHEMA dong_raw, dong_stats TO collector;
DO $$ BEGIN
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO collector', current_database());
END $$;
GRANT SELECT ON dong_raw.sales, dong_raw.stores, dong_raw.dong_codes TO collector;
GRANT SELECT, INSERT ON dong_raw.sales_2026, dong_raw.stores_2026, dong_stats.industry_quarter TO collector;
GRANT INSERT ON dong_stats.industry_quarter_refresh TO collector;
