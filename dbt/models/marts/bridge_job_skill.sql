{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['job_key', 'skill_key'], 'unique': true},
            {'columns': ['skill_key', 'job_key']},
        ]
    )
}}

WITH exploded AS (
    SELECT DISTINCT
        d.job_key,
        TRIM(s.skill_name) AS skill_name
    FROM {{ ref('int_job_postings_dedup') }} AS d
    CROSS JOIN LATERAL JSONB_ARRAY_ELEMENTS_TEXT(d.extracted_skills) AS s(skill_name)
)

SELECT
    e.job_key,
    ds.skill_key
FROM exploded AS e
INNER JOIN {{ ref('dim_skill') }} AS ds
    ON LOWER(e.skill_name) = LOWER(ds.skill_name)
