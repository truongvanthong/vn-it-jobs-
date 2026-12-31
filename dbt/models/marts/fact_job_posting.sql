{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['job_key'], 'unique': true},
            {'columns': ['source', 'source_job_id'], 'unique': true},
            {'columns': ['company_key']},
            {'columns': ['location_key']},
            {'columns': ['first_seen_date_key']},
            {'columns': ['last_seen_date_key']},
            {'columns': ['is_cross_source_duplicate', 'first_seen_date_key', 'job_key']},
        ]
    )
}}

SELECT
    job_key,
    source,
    source_job_id,
    MD5(company_name_normalized) AS company_key,
    MD5(city || '|' || country || '|' || is_remote::text) AS location_key,
    CASE
        WHEN posted_date BETWEEN DATE '2020-01-01' AND DATE '2030-12-31'
        THEN TO_CHAR(posted_date, 'YYYYMMDD')::integer
        ELSE TO_CHAR(first_seen_date, 'YYYYMMDD')::integer
    END AS posted_date_key,
    TO_CHAR(first_seen_date, 'YYYYMMDD')::integer AS first_seen_date_key,
    TO_CHAR(last_seen_date, 'YYYYMMDD')::integer AS last_seen_date_key,
    title,
    title_normalized,
    role_category,
    seniority_level,
    employment_type,
    url,
    salary_raw,
    salary_min_orig,
    salary_max_orig,
    salary_currency,
    salary_period,
    salary_min_vnd_monthly,
    salary_max_vnd_monthly,
    salary_is_disclosed,
    fx_rate_date,
    dedup_group_id,
    is_cross_source_duplicate,
    is_active,
    content_hash,
    updated_at
FROM {{ ref('int_job_postings_dedup') }}
