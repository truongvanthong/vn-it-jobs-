WITH raw_gh AS (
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
    WHERE r.source = 'greenhouse'
)

SELECT
    raw_id,
    source,
    source_job_id,
    url,
    scraped_at,
    scraped_date,
    content_hash,
    COALESCE(NULLIF(TRIM(payload ->> 'title'), ''), 'Untitled') AS title,
    COALESCE(
        NULLIF(TRIM(payload ->> 'company_name'), ''),
        NULLIF(TRIM(payload ->> '_company_display_name'), ''),
        'Unknown Company'
    ) AS company_name_display,
    NULL::text AS company_industry,
    NULLIF(TRIM(payload -> 'location' ->> 'name'), '') AS raw_location,
    (
        LOWER(COALESCE(payload -> 'location' ->> 'name', '')) LIKE '%remote%'
        OR LOWER(TRIM(COALESCE(payload -> 'location' ->> 'name', ''))) = 'vietnam'
    ) AS is_remote_source,
    NULLIF(TRIM(payload -> 'departments' -> 0 ->> 'name'), '') AS function_label,
    NULL::text AS experience_level_raw,
    NULL::text AS employment_type_raw,
    COALESCE(
        NULLIF(TRIM(payload ->> 'first_published'), '')::timestamptz,
        NULLIF(TRIM(payload ->> 'updated_at'), '')::timestamptz
    ) AS posted_at,
    salary_raw,
    salary_min_orig,
    salary_max_orig,
    salary_currency,
    salary_period,
    extracted_skills
FROM raw_gh
