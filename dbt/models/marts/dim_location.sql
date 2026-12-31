{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['location_key'], 'unique': true},
            {'columns': ['city', 'country', 'is_remote'], 'unique': true},
        ]
    )
}}

WITH distinct_locations AS (
    SELECT DISTINCT
        city,
        region,
        country,
        is_remote
    FROM {{ ref('int_job_postings_dedup') }}
)

SELECT
    MD5(city || '|' || country || '|' || is_remote::text) AS location_key,
    city,
    region,
    country,
    is_remote
FROM distinct_locations
