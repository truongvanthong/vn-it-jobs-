-- Global daily usage counter for LLM-backed RAG endpoints (independent of client IP).
-- Survives stateless container restarts (e.g. Render Free spin-down).

CREATE TABLE IF NOT EXISTS ops.rag_daily_usage (
    usage_date      DATE PRIMARY KEY,
    request_count   INTEGER NOT NULL DEFAULT 0 CHECK (request_count >= 0),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
