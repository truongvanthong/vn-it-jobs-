-- Fails if any salary column stores 0 or negative values ("Thỏa thuận" MUST be NULL, never 0).
SELECT
    job_key,
    salary_raw,
    salary_min_orig,
    salary_max_orig,
    salary_min_vnd_monthly,
    salary_max_vnd_monthly
FROM {{ ref('fact_job_posting') }}
WHERE (salary_min_orig IS NOT NULL AND salary_min_orig <= 0)
   OR (salary_max_orig IS NOT NULL AND salary_max_orig <= 0)
   OR (salary_min_vnd_monthly IS NOT NULL AND salary_min_vnd_monthly <= 0)
   OR (salary_max_vnd_monthly IS NOT NULL AND salary_max_vnd_monthly <= 0)
