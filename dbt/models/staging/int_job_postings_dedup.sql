WITH tech_postings AS (
    SELECT *
    FROM {{ ref('stg_job_postings') }}
    WHERE is_tech_role = TRUE
),

max_snapshot AS (
    SELECT MAX(scraped_date) AS latest_scraped_date
    FROM tech_postings
),

per_job_history AS (
    SELECT
        source,
        source_job_id,
        MIN(scraped_at) AS first_seen_at,
        MIN(scraped_date) AS first_seen_date,
        MAX(scraped_date) AS last_seen_date,
        MAX(scraped_at) AS last_seen_at
    FROM tech_postings
    GROUP BY source, source_job_id
),

latest_per_job AS (
    SELECT
        tp.*,
        ROW_NUMBER() OVER (
            PARTITION BY tp.source, tp.source_job_id
            ORDER BY tp.scraped_at DESC, tp.raw_id DESC
        ) AS rn
    FROM tech_postings AS tp
),

consolidated AS (
    SELECT
        lp.source,
        lp.source_job_id,
        MD5(lp.source || '|' || lp.source_job_id) AS job_key,
        lp.url,
        lp.title,
        lp.title_normalized,
        lp.company_name_display,
        lp.company_name_normalized,
        lp.company_industry,
        lp.city,
        lp.region,
        lp.country,
        lp.is_remote,
        lp.role_category,
        lp.seniority_level,
        lp.employment_type,
        lp.posted_at,
        COALESCE(lp.posted_at::date, h.first_seen_date) AS posted_date,
        h.first_seen_at,
        h.first_seen_date,
        h.last_seen_date,
        (h.last_seen_date >= (ms.latest_scraped_date - INTERVAL '3 days')::date) AS is_active,
        lp.salary_raw,
        lp.salary_min_orig,
        lp.salary_max_orig,
        lp.salary_currency,
        lp.salary_period,
        lp.salary_min_vnd_monthly,
        lp.salary_max_vnd_monthly,
        lp.salary_is_disclosed,
        lp.fx_rate_date,
        lp.extracted_skills,
        lp.content_hash,
        h.last_seen_at AS updated_at,
        MD5(lp.company_name_normalized || '|' || lp.title_normalized || '|' || lp.city) AS dedup_group_id
    FROM latest_per_job AS lp
    INNER JOIN per_job_history AS h
        ON h.source = lp.source AND h.source_job_id = lp.source_job_id
    CROSS JOIN max_snapshot AS ms
    WHERE lp.rn = 1
),

flagged AS (
    SELECT
        c.*,
        (
            c.source <> FIRST_VALUE(c.source) OVER (
                PARTITION BY c.dedup_group_id
                ORDER BY c.first_seen_at ASC, c.source ASC, c.source_job_id ASC
            )
        ) AS is_cross_source_duplicate
    FROM consolidated AS c
)

SELECT * FROM flagged
