{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['company_key'], 'unique': true},
            {'columns': ['company_name_normalized'], 'unique': true},
        ]
    )
}}

WITH ranked AS (
    SELECT
        company_name_normalized,
        company_name_display,
        company_industry,
        first_seen_at,
        ROW_NUMBER() OVER (
            PARTITION BY company_name_normalized
            ORDER BY updated_at DESC
        ) AS rn,
        MIN(first_seen_at) OVER (PARTITION BY company_name_normalized) AS company_first_seen_at
    FROM {{ ref('int_job_postings_dedup') }}
)

SELECT
    MD5(company_name_normalized) AS company_key,
    company_name_normalized,
    company_name_display,
    company_industry AS industry,
    company_first_seen_at AS first_seen_at
FROM ranked
WHERE rn = 1
