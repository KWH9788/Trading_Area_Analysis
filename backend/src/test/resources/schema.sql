CREATE TABLE IF NOT EXISTS collection_run (
    id UUID PRIMARY KEY,
    source VARCHAR(100) NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    finished_at TIMESTAMP WITH TIME ZONE,
    failure_reason VARCHAR(32),
    attempted_pages INTEGER,
    attempted_read_rows INTEGER,
    attempted_inserts INTEGER,
    attempted_duplicates INTEGER,
    attempted_outside_selection INTEGER,
    status VARCHAR(20) NOT NULL CHECK (status IN ('running', 'success', 'partial', 'failed')),
    CHECK (finished_at IS NULL OR finished_at >= started_at)
);
CREATE TABLE IF NOT EXISTS quarterly_observation (
    source VARCHAR(10) NOT NULL,
    quarter CHAR(5) NOT NULL,
    area_code VARCHAR(20) NOT NULL,
    industry_code VARCHAR(20) NOT NULL,
    raw_json TEXT NOT NULL,
    raw_file VARCHAR(255) NOT NULL,
    raw_sha256 CHAR(64) NOT NULL,
    probe_id VARCHAR(64) NOT NULL,
    collected_at TIMESTAMP WITH TIME ZONE NOT NULL,
    PRIMARY KEY (source, quarter, area_code, industry_code)
);
CREATE TABLE IF NOT EXISTS quarterly_import_run (
    id UUID PRIMARY KEY,
    probe_id VARCHAR(64) NOT NULL,
    imported_at TIMESTAMP WITH TIME ZONE NOT NULL,
    pages INTEGER NOT NULL,
    read_rows INTEGER NOT NULL,
    inserted_rows INTEGER NOT NULL,
    duplicate_rows INTEGER NOT NULL,
    outside_selection INTEGER NOT NULL,
    api_calls INTEGER,
    api_retries INTEGER,
    scan_status VARCHAR(20) NOT NULL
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
