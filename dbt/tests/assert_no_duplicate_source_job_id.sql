-- Fails if natural key (source, source_job_id) appears more than once in fact_job_posting.
SELECT
    source,
    source_job_id,
    COUNT(*) AS cnt
FROM {{ ref('fact_job_posting') }}
GROUP BY source, source_job_id
HAVING COUNT(*) > 1
