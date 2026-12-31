-- Persistent vector cache in PostgreSQL for zero-cost, no-credit-card Qdrant :memory: hydration
-- on ephemeral free-tier hosts (e.g. Render Free), while local Docker Compose can still use Qdrant server.

CREATE TABLE IF NOT EXISTS raw.job_embeddings (
    job_key         TEXT PRIMARY KEY,
    point_id        TEXT NOT NULL UNIQUE,
    content_hash    TEXT NOT NULL,
    embedding_model TEXT NOT NULL,
    embedding       REAL[] NOT NULL,
    payload         JSONB NOT NULL,
    embedded_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_job_embeddings_embedded_at
    ON raw.job_embeddings (embedded_at DESC);
