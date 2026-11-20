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
CREATE TABLE IF NOT EXISTS store_snapshot (
    area_code VARCHAR(7) PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES collection_run(id),
    collected_at TIMESTAMP WITH TIME ZONE NOT NULL,
    reference_month VARCHAR(6),
    boundary_sha256 CHAR(64) NOT NULL,
    source_count INTEGER NOT NULL,
    unmapped_count INTEGER NOT NULL,
    outside_count INTEGER NOT NULL,
    store_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS store_listing (
    area_code VARCHAR(7) NOT NULL REFERENCES store_snapshot(area_code),
    business_id TEXT NOT NULL,
    run_id UUID NOT NULL REFERENCES collection_run(id),
    name TEXT NOT NULL,
    branch_name TEXT,
    industry_code TEXT,
    industry_name TEXT,
    road_address TEXT,
    longitude DOUBLE PRECISION NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (area_code, business_id)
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
CREATE TABLE IF NOT EXISTS population_observation (
    area_code VARCHAR(20) NOT NULL,
    observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
    population_min INTEGER NOT NULL CHECK (population_min >= 0),
    population_max INTEGER NOT NULL CHECK (population_max >= population_min),
    first_collected_at TIMESTAMP WITH TIME ZONE NOT NULL,
    first_source_run VARCHAR(64) NOT NULL,
    PRIMARY KEY (area_code, observed_at)
);
CREATE TABLE IF NOT EXISTS population_import_run (
    id UUID PRIMARY KEY,
    source_run VARCHAR(64) NOT NULL,
    source_kind VARCHAR(32) NOT NULL,
    area_code VARCHAR(20) NOT NULL,
    observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
    collected_at TIMESTAMP WITH TIME ZONE NOT NULL,
    collected_time_basis VARCHAR(32) NOT NULL,
    raw_sha256 CHAR(64) NOT NULL,
    outcome VARCHAR(16) NOT NULL CHECK (outcome IN ('inserted', 'duplicate')),
    stored_at TIMESTAMP WITH TIME ZONE
);
