-- D2: source rows remain in local raw files; record their hashes and locations.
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
    scan_status VARCHAR(20) NOT NULL CHECK (scan_status IN ('partial'))
);
