WITH raw_jobicy AS (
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
    WHERE r.source = 'jobicy'
)

SELECT
    raw_id,
    source,
    source_job_id,
    url,
    scraped_at,
    scraped_date,
    content_hash,
    COALESCE(NULLIF(TRIM(payload ->> 'jobTitle'), ''), 'Untitled') AS title,
    COALESCE(NULLIF(TRIM(payload ->> 'companyName'), ''), 'Unknown Company') AS company_name_display,
    NULLIF(TRIM(payload -> 'jobIndustry' ->> 0), '') AS company_industry,
    COALESCE(NULLIF(TRIM(payload ->> 'jobGeo'), ''), 'Anywhere') AS raw_location,
    TRUE AS is_remote_source,
    NULLIF(TRIM(payload -> 'jobIndustry' ->> 0), '') AS function_label,
    NULLIF(TRIM(payload ->> 'jobLevel'), '') AS experience_level_raw,
    NULLIF(TRIM(payload -> 'jobType' ->> 0), '') AS employment_type_raw,
    NULLIF(TRIM(payload ->> 'pubDate'), '')::timestamptz AS posted_at,
    salary_raw,
    salary_min_orig,
    salary_max_orig,
    salary_currency,
    salary_period,
    extracted_skills
FROM raw_jobicy
