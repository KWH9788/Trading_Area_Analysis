CREATE TABLE IF NOT EXISTS collection_run (
    id UUID PRIMARY KEY,
    source VARCHAR(100) NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    finished_at TIMESTAMP WITH TIME ZONE,
    status VARCHAR(20) NOT NULL CHECK (status IN ('running', 'success', 'partial', 'failed')),
    CHECK (finished_at IS NULL OR finished_at >= started_at)
);
