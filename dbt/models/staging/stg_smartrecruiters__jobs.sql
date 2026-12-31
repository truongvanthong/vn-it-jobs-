WITH raw_sr AS (
    SELECT
        r.raw_id,
        r.source,
        r.source_job_id,
        r.url,
        r.scraped_at,
        r.scraped_date,
        r.content_hash,
        r.payload,
        f.salary_raw,
        f.salary_min_orig,
        f.salary_max_orig,
        f.salary_currency,
        f.salary_period,
        COALESCE(f.extracted_skills, '[]'::jsonb) AS extracted_skills
    FROM {{ source('raw', 'job_postings_raw') }} AS r
    LEFT JOIN {{ source('raw', 'job_extracted_features') }} AS f
        ON f.raw_id = r.raw_id
    WHERE r.source = 'smartrecruiters'
)

SELECT
    raw_id,
    source,
    source_job_id,
    url,
    scraped_at,
    scraped_date,
    content_hash,
    COALESCE(NULLIF(TRIM(payload ->> 'name'), ''), 'Untitled') AS title,
    COALESCE(
        NULLIF(TRIM(payload -> 'company' ->> 'name'), ''),
        NULLIF(TRIM(payload -> 'company' ->> 'identifier'), ''),
        'Unknown Company'
    ) AS company_name_display,
    NULLIF(TRIM(payload -> 'industry' ->> 'label'), '') AS company_industry,
    NULLIF(TRIM(payload -> 'location' ->> 'city'), '') AS raw_location,
    COALESCE((payload -> 'location' ->> 'remote')::boolean, FALSE) AS is_remote_source,
    NULLIF(TRIM(payload -> 'function' ->> 'label'), '') AS function_label,
    NULLIF(TRIM(payload -> 'experienceLevel' ->> 'label'), '') AS experience_level_raw,
    NULLIF(TRIM(payload -> 'typeOfEmployment' ->> 'label'), '') AS employment_type_raw,
    NULLIF(TRIM(payload ->> 'releasedDate'), '')::timestamptz AS posted_at,
    salary_raw,
    salary_min_orig,
    salary_max_orig,
    salary_currency,
    salary_period,
    extracted_skills
FROM raw_sr
