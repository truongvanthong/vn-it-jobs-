-- Fails if any posting has min salary greater than max salary (original or normalized VND).
SELECT
    job_key,
    salary_min_orig,
    salary_max_orig,
    salary_min_vnd_monthly,
    salary_max_vnd_monthly
FROM {{ ref('fact_job_posting') }}
WHERE (
    salary_min_orig IS NOT NULL
    AND salary_max_orig IS NOT NULL
    AND salary_min_orig > salary_max_orig
)
OR (
    salary_min_vnd_monthly IS NOT NULL
    AND salary_max_vnd_monthly IS NOT NULL
    AND salary_min_vnd_monthly > salary_max_vnd_monthly
)
