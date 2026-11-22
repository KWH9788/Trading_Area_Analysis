-- Apply in one transaction to the database with the historical 250 m files.
CREATE UNIQUE INDEX IF NOT EXISTS population_250m_observation_key
    ON dong_raw.population_250m ("일자", ("시간"::integer), btrim("행정동코드"));

CREATE TABLE IF NOT EXISTS dong_raw.population_250m_refresh (
    observed_on date PRIMARY KEY,
    collected_at timestamptz NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    row_count integer NOT NULL CHECK (row_count > 0)
);

GRANT USAGE ON SCHEMA dong_raw TO collector;
GRANT SELECT, INSERT ON dong_raw.population_250m TO collector;
GRANT INSERT ON dong_raw.population_250m_refresh TO collector;
