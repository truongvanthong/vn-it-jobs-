-- Idempotent warehouse bootstrap for Phase 2 (ops + raw layers)
-- Follows PostgreSQL best practices: lowercase snake_case, BIGINT IDENTITY, TIMESTAMPTZ, NUMERIC, FK indexes.

CREATE SCHEMA IF NOT EXISTS ops;
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS marts;

CREATE TABLE IF NOT EXISTS ops.pipeline_runs (
    run_id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dag_id                  TEXT NOT NULL,
    dag_run_id              TEXT NOT NULL,
    run_date                DATE NOT NULL,
    source                  TEXT NOT NULL,
    status                  TEXT NOT NULL CHECK (status IN ('running', 'success', 'failed', 'partial')),
    started_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at             TIMESTAMPTZ,
    extracted_count         INTEGER NOT NULL DEFAULT 0,
    loaded_raw_count        INTEGER NOT NULL DEFAULT 0,
    skipped_duplicate_count INTEGER NOT NULL DEFAULT 0,
    dbt_models_passed       INTEGER,
    dbt_tests_failed        INTEGER,
    missing_salary_rate     NUMERIC(5, 4),
    missing_location_rate   NUMERIC(5, 4),
    alert_flags             JSONB NOT NULL DEFAULT '[]'::jsonb,
    error_message           TEXT,
    CONSTRAINT uq_pipeline_runs_dag_run_source UNIQUE (dag_run_id, source)
);

CREATE INDEX IF NOT EXISTS idx_pipeline_runs_source_run_date
    ON ops.pipeline_runs (source, run_date DESC);

CREATE TABLE IF NOT EXISTS raw.job_postings_raw (
    raw_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source          TEXT NOT NULL,
    source_job_id   TEXT NOT NULL,
    url             TEXT NOT NULL,
    scraped_at      TIMESTAMPTZ NOT NULL,
    scraped_date    DATE NOT NULL,
    content_hash    TEXT NOT NULL,
    payload         JSONB NOT NULL,
    pipeline_run_id BIGINT REFERENCES ops.pipeline_runs (run_id),
    CONSTRAINT uq_job_postings_raw_source_job_day UNIQUE (source, source_job_id, scraped_date)
);

CREATE INDEX IF NOT EXISTS idx_job_postings_raw_scraped_date_source
    ON raw.job_postings_raw (scraped_date, source);

CREATE INDEX IF NOT EXISTS idx_job_postings_raw_source_job_scraped_at
    ON raw.job_postings_raw (source, source_job_id, scraped_at DESC);

CREATE INDEX IF NOT EXISTS idx_job_postings_raw_pipeline_run_id
    ON raw.job_postings_raw (pipeline_run_id);
