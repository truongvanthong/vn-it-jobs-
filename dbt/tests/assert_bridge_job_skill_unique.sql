-- Fails if any (job_key, skill_key) pair is duplicated in bridge_job_skill.
SELECT
    job_key,
    skill_key,
    COUNT(*) AS cnt
FROM {{ ref('bridge_job_skill') }}
GROUP BY job_key, skill_key
HAVING COUNT(*) > 1
