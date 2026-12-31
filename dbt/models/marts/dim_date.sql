{{
    config(
        materialized='table',
        indexes=[
            {'columns': ['date_key'], 'unique': true},
            {'columns': ['full_date'], 'unique': true},
        ]
    )
}}

WITH spine AS (
    SELECT gs::date AS full_date
    FROM GENERATE_SERIES(
        DATE '2020-01-01',
        DATE '2030-12-31',
        INTERVAL '1 day'
    ) AS gs
)

SELECT
    TO_CHAR(full_date, 'YYYYMMDD')::integer AS date_key,
    full_date,
    EXTRACT(YEAR FROM full_date)::smallint AS year,
    EXTRACT(QUARTER FROM full_date)::smallint AS quarter,
    EXTRACT(MONTH FROM full_date)::smallint AS month,
    EXTRACT(WEEK FROM full_date)::smallint AS iso_week,
    DATE_TRUNC('week', full_date)::date AS week_start_date,
    EXTRACT(ISODOW FROM full_date)::smallint AS day_of_week,
    (EXTRACT(ISODOW FROM full_date) IN (6, 7)) AS is_weekend
FROM spine
