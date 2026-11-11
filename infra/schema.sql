-- Initial run metadata only. Source-specific tables require verified contracts.
CREATE TABLE IF NOT EXISTS collection_run (
    id UUID PRIMARY KEY,
    source VARCHAR(100) NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL CHECK (status IN ('running', 'success', 'partial', 'failed')),
    CHECK (finished_at IS NULL OR finished_at >= started_at)
);
