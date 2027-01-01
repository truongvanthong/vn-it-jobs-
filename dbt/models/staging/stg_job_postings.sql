WITH unioned AS (
    SELECT * FROM {{ ref('stg_smartrecruiters__jobs') }}
    UNION ALL
    SELECT * FROM {{ ref('stg_jobicy__jobs') }}
    UNION ALL
    SELECT * FROM {{ ref('stg_greenhouse__jobs') }}
),

location_normalized AS (
    SELECT
        u.*,
        LOWER(TRIM(COALESCE(u.raw_location, ''))) AS raw_location_lower,
        la.city_standard,
        la.region AS mapped_region,
        la.country AS mapped_country,
        la.is_remote_hint
    FROM unioned AS u
    LEFT JOIN {{ ref('location_aliases') }} AS la
        ON LOWER(TRIM(COALESCE(u.raw_location, ''))) = la.raw_city_lower
),

enriched AS (
    SELECT
        ln.raw_id,
        ln.source,
        ln.source_job_id,
        ln.url,
        ln.scraped_at,
        ln.scraped_date,
        ln.content_hash,
        ln.title,
        TRIM(REGEXP_REPLACE(LOWER(ln.title), '[^a-z0-9\s]+', ' ', 'g')) AS title_normalized,
        ln.company_name_display,
        LOWER(TRIM(ln.company_name_display)) AS company_name_normalized,
        ln.company_industry,
        ln.raw_location,
        CASE
            WHEN ln.city_standard IS NOT NULL THEN ln.city_standard
            WHEN ln.raw_location_lower LIKE '%ho chi minh%' OR ln.raw_location_lower LIKE '%hcmc%' THEN 'Ho Chi Minh City'
            WHEN ln.raw_location_lower LIKE '%hanoi%' OR ln.raw_location_lower LIKE '%ha noi%' THEN 'Hanoi'
            WHEN ln.raw_location_lower LIKE '%da nang%' THEN 'Da Nang'
            WHEN ln.raw_location_lower LIKE '%vietnam%' THEN 'Remote (Vietnam)'
            WHEN ln.is_remote_source THEN 'Remote (APAC/Global)'
            ELSE 'Other'
        END AS city,
        CASE
            WHEN ln.mapped_region IS NOT NULL THEN ln.mapped_region
            WHEN ln.raw_location_lower LIKE '%ho chi minh%' OR ln.raw_location_lower LIKE '%hcmc%' THEN 'South'
            WHEN ln.raw_location_lower LIKE '%hanoi%' OR ln.raw_location_lower LIKE '%ha noi%' THEN 'North'
            WHEN ln.raw_location_lower LIKE '%da nang%' THEN 'Central'
            WHEN ln.raw_location_lower LIKE '%vietnam%' THEN 'Remote'
            WHEN ln.is_remote_source THEN 'Remote/Global'
            ELSE 'Unknown'
        END AS region,
        CASE
            WHEN ln.mapped_country IS NOT NULL THEN ln.mapped_country
            WHEN ln.raw_location_lower LIKE '%vietnam%'
                OR ln.raw_location_lower LIKE '%ho chi minh%'
                OR ln.raw_location_lower LIKE '%hanoi%'
                OR ln.raw_location_lower LIKE '%da nang%'
                OR NOT ln.is_remote_source THEN 'Vietnam'
            ELSE 'Global/APAC'
        END AS country,
        (ln.is_remote_source OR COALESCE(ln.is_remote_hint, FALSE)) AS is_remote,
        ln.function_label,
        ln.experience_level_raw,
        CASE
            WHEN LOWER(COALESCE(ln.employment_type_raw, '')) LIKE '%intern%' THEN 'internship'
            WHEN LOWER(COALESCE(ln.employment_type_raw, '')) LIKE '%part%' THEN 'part_time'
            WHEN LOWER(COALESCE(ln.employment_type_raw, '')) LIKE '%contract%'
                OR LOWER(COALESCE(ln.employment_type_raw, '')) LIKE '%freelance%' THEN 'contract'
            WHEN LOWER(COALESCE(ln.employment_type_raw, '')) LIKE '%full%'
                OR LOWER(COALESCE(ln.employment_type_raw, '')) LIKE '%permanent%' THEN 'full_time'
            ELSE 'unknown'
        END AS employment_type,
        -- Fine-grained staging tech role guard (catches non-IT edge cases without deleting raw rows)
        NOT (
            LOWER(ln.title) ~ '(demand planning|campaign planning|quality rater|ads rater)'
            AND LOWER(ln.title) !~ '(software|data engineer|developer|backend|frontend|devops|machine learning)'
        ) AS is_tech_role,
        CASE
            WHEN LOWER(ln.title) ~ '(machine learning|deep learning|\yai\y|mlops|llm|data scien|nlp|computer vision)' THEN 'ai_ml'
            WHEN LOWER(ln.title) ~ '(data engineer|analytics engineer|data analyst|business intelligence|\ybi\y|data platform|streaming data|etl|database|dba)' THEN 'data'
            WHEN LOWER(ln.title) ~ '(devops|devsecops|\ysre\y|site reliability|cloud|infrastructure|platform engineer|kubernetes|system admin|network)' THEN 'devops_cloud'
            WHEN LOWER(ln.title) ~ '(security|cybersecurity|infosec|pentest|\ysoc\y)' THEN 'security'
            WHEN LOWER(ln.title) ~ '(embedded|firmware|autosar|iot|hardware|microcontroller)' THEN 'embedded'
            WHEN LOWER(ln.title) ~ '(android|\yios\y|mobile|flutter|react native)' THEN 'mobile'
            WHEN LOWER(ln.title) ~ '(full[\s\-]?stack)' THEN 'fullstack'
            WHEN LOWER(ln.title) ~ '(front[\s\-]?end|react|angular|vue|ui/ux|ux/ui|web developer)' THEN 'frontend'
            WHEN LOWER(ln.title) ~ '(back[\s\-]?end|java|golang|python|node|php|\.net|dotnet|spring|\yapi\y)' THEN 'backend'
            WHEN LOWER(ln.title) ~ '(\yqa\y|\yqc\y|test|testing|quality assurance|automation test|sdet)' THEN 'qa_testing'
            WHEN LOWER(ln.title) ~ '(\ysap\y|\yerp\y|abap|s/4hana)' THEN 'erp_sap'
            WHEN LOWER(ln.title) ~ '(product manager|product owner|business analyst|scrum|agile|project manager)' THEN 'product_ba'
            WHEN LOWER(ln.title) ~ '(software|developer|engineer|architect|programmer|tech lead)' THEN 'software_general'
            ELSE 'other'
        END AS role_category,
        CASE
            WHEN LOWER(ln.title) ~ '(\yintern\y|internship|thực tập)'
                OR LOWER(COALESCE(ln.experience_level_raw, '')) LIKE '%intern%' THEN 'intern'
            WHEN LOWER(ln.title) ~ '(fresher|graduate|trainee)' THEN 'fresher'
            WHEN LOWER(ln.title) ~ '(director|head of|\yvp\y|chief|manager|principal|staff|architect|\ylead\y|tech lead)'
                OR LOWER(COALESCE(ln.experience_level_raw, '')) ~ '(director|executive)' THEN 'lead_manager'
            WHEN LOWER(ln.title) ~ '(senior|\ysr\.?\y)' THEN 'senior'
            WHEN LOWER(ln.title) ~ '(junior|\yjr\.?\y|entry)'
                OR LOWER(COALESCE(ln.experience_level_raw, '')) LIKE '%entry%' THEN 'junior'
            WHEN LOWER(ln.title) ~ '(mid|middle)'
                OR LOWER(COALESCE(ln.experience_level_raw, '')) ~ '(associate|mid)' THEN 'middle'
            ELSE 'unknown'
        END AS seniority_level,
        ln.posted_at,
        ln.salary_raw,
        ln.salary_min_orig,
        ln.salary_max_orig,
        ln.salary_currency,
        ln.salary_period,
        (ln.salary_min_orig IS NOT NULL OR ln.salary_max_orig IS NOT NULL) AS salary_is_disclosed,
        CASE
            WHEN ln.salary_min_orig IS NULL OR fx.rate_to_vnd IS NULL THEN NULL
            WHEN ln.salary_period = 'monthly' THEN ROUND((ln.salary_min_orig * fx.rate_to_vnd::numeric)::numeric, 2)
            WHEN ln.salary_period = 'yearly' THEN ROUND(((ln.salary_min_orig * fx.rate_to_vnd::numeric) / 12.0)::numeric, 2)
            WHEN ln.salary_period = 'hourly' THEN ROUND(((ln.salary_min_orig * fx.rate_to_vnd::numeric) * 160.0)::numeric, 2)
            ELSE NULL
        END AS salary_min_vnd_monthly,
        CASE
            WHEN ln.salary_max_orig IS NULL OR fx.rate_to_vnd IS NULL THEN NULL
            WHEN ln.salary_period = 'monthly' THEN ROUND((ln.salary_max_orig * fx.rate_to_vnd::numeric)::numeric, 2)
            WHEN ln.salary_period = 'yearly' THEN ROUND(((ln.salary_max_orig * fx.rate_to_vnd::numeric) / 12.0)::numeric, 2)
            WHEN ln.salary_period = 'hourly' THEN ROUND(((ln.salary_max_orig * fx.rate_to_vnd::numeric) * 160.0)::numeric, 2)
            ELSE NULL
        END AS salary_max_vnd_monthly,
        CASE
            WHEN (ln.salary_min_orig IS NOT NULL OR ln.salary_max_orig IS NOT NULL)
                AND fx.effective_date IS NOT NULL
            THEN fx.effective_date::date
            ELSE NULL
        END AS fx_rate_date,
        ln.extracted_skills
    FROM location_normalized AS ln
    LEFT JOIN {{ ref('fx_rates') }} AS fx
        ON UPPER(COALESCE(ln.salary_currency, '')) = UPPER(fx.currency)
)

SELECT * FROM enriched
