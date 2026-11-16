-- D2: source rows remain in local raw files; record their hashes and locations.
BEGIN;
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS failure_reason VARCHAR(32);
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS attempted_pages INTEGER;
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS attempted_read_rows INTEGER;
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS attempted_inserts INTEGER;
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS attempted_duplicates INTEGER;
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS attempted_outside_selection INTEGER;
CREATE TABLE IF NOT EXISTS quarterly_observation (
    source VARCHAR(10) NOT NULL CHECK (source IN ('sales', 'stores')),
    quarter CHAR(5) NOT NULL,
    area_code VARCHAR(20) NOT NULL,
    industry_code VARCHAR(20) NOT NULL,
    raw_json TEXT NOT NULL,
    raw_file VARCHAR(255) NOT NULL,
    raw_sha256 CHAR(64) NOT NULL,
    probe_id VARCHAR(64) NOT NULL,
    collected_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (source, quarter, area_code, industry_code)
);
CREATE TABLE IF NOT EXISTS quarterly_import_run (
    id UUID PRIMARY KEY,
    probe_id VARCHAR(64) NOT NULL,
    imported_at TIMESTAMPTZ NOT NULL,
    pages INTEGER NOT NULL CHECK (pages >= 0),
    read_rows INTEGER NOT NULL CHECK (read_rows >= 0),
    inserted_rows INTEGER NOT NULL CHECK (inserted_rows >= 0),
    duplicate_rows INTEGER NOT NULL CHECK (duplicate_rows >= 0),
    outside_selection INTEGER NOT NULL CHECK (outside_selection >= 0),
    api_calls INTEGER CHECK (api_calls >= 0),
    api_retries INTEGER CHECK (api_retries >= 0),
    scan_status VARCHAR(20) NOT NULL CHECK (scan_status IN ('partial', 'pages_read'))
);
CREATE TABLE IF NOT EXISTS quarterly_observation_conflict (
    run_id UUID PRIMARY KEY,
    source VARCHAR(10) NOT NULL,
    quarter CHAR(5) NOT NULL,
    area_code VARCHAR(20) NOT NULL,
    industry_code VARCHAR(20) NOT NULL,
    existing_probe_id VARCHAR(64) NOT NULL,
    existing_page_sha256 CHAR(64) NOT NULL,
    incoming_probe_id VARCHAR(64) NOT NULL,
    incoming_filename VARCHAR(255) NOT NULL,
    incoming_page_sha256 CHAR(64) NOT NULL
);
-- Upgrade the earlier D2-only constraint without deleting data; PostgreSQL DDL is transactional.
ALTER TABLE quarterly_import_run ADD COLUMN IF NOT EXISTS api_calls INTEGER CHECK (api_calls >= 0);
ALTER TABLE quarterly_import_run ADD COLUMN IF NOT EXISTS api_retries INTEGER CHECK (api_retries >= 0);
ALTER TABLE quarterly_import_run DROP CONSTRAINT IF EXISTS quarterly_import_run_scan_status_check;
ALTER TABLE quarterly_import_run ADD CONSTRAINT quarterly_import_run_scan_status_check
    CHECK (scan_status IN ('partial', 'pages_read'));
COMMIT;
