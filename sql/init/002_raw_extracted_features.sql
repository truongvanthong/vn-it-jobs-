-- Phase 3 table storing deterministic Python-parsed salary and skills linked 1-1 to raw.job_postings_raw.
-- Keeps raw.job_postings_raw 100% immutable while allowing unit-tested Python parsing before dbt SQL models.

CREATE TABLE IF NOT EXISTS raw.job_extracted_features (
    raw_id           BIGINT PRIMARY KEY REFERENCES raw.job_postings_raw (raw_id) ON DELETE CASCADE,
    parser_version   TEXT NOT NULL,
    salary_raw       TEXT,
    salary_min_orig  NUMERIC(14, 2) CHECK (salary_min_orig IS NULL OR salary_min_orig > 0),
    salary_max_orig  NUMERIC(14, 2) CHECK (salary_max_orig IS NULL OR salary_max_orig > 0),
    salary_currency  TEXT,
    salary_period    TEXT CHECK (salary_period IS NULL OR salary_period IN ('hourly', 'monthly', 'yearly', 'unknown')),
    extracted_skills JSONB NOT NULL DEFAULT '[]'::jsonb,
    parsed_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_salary_min_lte_max
        CHECK (
            salary_min_orig IS NULL
            OR salary_max_orig IS NULL
            OR salary_min_orig <= salary_max_orig
        )
);

CREATE INDEX IF NOT EXISTS idx_job_extracted_features_parser_version
    ON raw.job_extracted_features (parser_version);

CREATE INDEX IF NOT EXISTS idx_job_extracted_features_skills_gin
    ON raw.job_extracted_features USING GIN (extracted_skills);
