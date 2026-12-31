{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['skill_key'], 'unique': true},
            {'columns': ['skill_name'], 'unique': true},
        ]
    )
}}

SELECT
    MD5(LOWER(TRIM(skill_name))) AS skill_key,
    TRIM(skill_name) AS skill_name,
    TRIM(skill_category) AS skill_category
FROM {{ ref('skills_catalog') }}
