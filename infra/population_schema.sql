-- D3 population observations. Apply infra/schema.sql first.
BEGIN;
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS failure_reason VARCHAR(32);
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS attempted_pages INTEGER;
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS attempted_read_rows INTEGER;
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS attempted_inserts INTEGER;
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS attempted_duplicates INTEGER;
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS attempted_outside_selection INTEGER;
CREATE TABLE IF NOT EXISTS population_observation (
    area_code VARCHAR(20) NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    population_min INTEGER NOT NULL CHECK (population_min >= 0),
    population_max INTEGER NOT NULL CHECK (population_max >= population_min),
    first_collected_at TIMESTAMPTZ NOT NULL,
    first_source_run VARCHAR(64) NOT NULL,
    PRIMARY KEY (area_code, observed_at)
);
CREATE TABLE IF NOT EXISTS population_import_run (
    id UUID PRIMARY KEY,
    source_run VARCHAR(64) NOT NULL,
    source_kind VARCHAR(32) NOT NULL,
    area_code VARCHAR(20) NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    collected_at TIMESTAMPTZ NOT NULL,
    collected_time_basis VARCHAR(32) NOT NULL,
    raw_sha256 CHAR(64) NOT NULL,
    outcome VARCHAR(16) NOT NULL CHECK (outcome IN ('inserted', 'duplicate')),
    stored_at TIMESTAMPTZ
);
-- Older records do not contain DB write time; keep it unknown rather than inventing a value.
ALTER TABLE population_import_run ADD COLUMN IF NOT EXISTS stored_at TIMESTAMPTZ;
COMMIT;
