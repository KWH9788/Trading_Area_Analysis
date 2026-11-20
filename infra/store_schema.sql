BEGIN;
ALTER TABLE collection_run ADD COLUMN IF NOT EXISTS failure_reason VARCHAR(32);
CREATE INDEX IF NOT EXISTS collection_run_source_time_idx ON collection_run (source, started_at DESC, id DESC);

CREATE TABLE IF NOT EXISTS store_snapshot (
    area_code VARCHAR(7) PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES collection_run(id),
    collected_at TIMESTAMPTZ NOT NULL,
    reference_month VARCHAR(6),
    boundary_sha256 CHAR(64) NOT NULL,
    source_count INTEGER NOT NULL CHECK (source_count >= 0),
    unmapped_count INTEGER NOT NULL CHECK (unmapped_count >= 0),
    outside_count INTEGER NOT NULL CHECK (outside_count >= 0),
    store_count INTEGER NOT NULL CHECK (store_count >= 0),
    CHECK (source_count = unmapped_count + outside_count + store_count)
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
    longitude DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    latitude DOUBLE PRECISION NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    PRIMARY KEY (area_code, business_id)
);
CREATE INDEX IF NOT EXISTS store_listing_snapshot_idx ON store_listing (area_code, run_id, business_id);
COMMIT;
