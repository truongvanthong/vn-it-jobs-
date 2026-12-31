"""Reconcile FastAPI / Dashboard endpoints against direct PostgreSQL marts SQL queries."""

import sys

import httpx

from src.config import Settings
from src.db.connection import get_connection


def main() -> int:
    settings = Settings()
    api_base = "http://api:8000"
    dashboard_health_url = "http://dashboard:8501/_stcore/health"

    # 1. Fetch live API & Dashboard responses
    health = httpx.get(f"{api_base}/health", timeout=10.0)
    health.raise_for_status()
    health_json = health.json()

    jobs_resp = httpx.get(f"{api_base}/jobs?page=1&page_size=20", timeout=10.0)
    jobs_resp.raise_for_status()
    jobs_json = jobs_resp.json()

    skills_resp = httpx.get(f"{api_base}/stats/skills?limit=10", timeout=10.0)
    skills_resp.raise_for_status()
    skills_json = skills_resp.json()

    salary_resp = httpx.get(f"{api_base}/stats/salary", timeout=10.0)
    salary_resp.raise_for_status()
    salary_json = salary_resp.json()

    loc_resp = httpx.get(f"{api_base}/stats/locations", timeout=10.0)
    loc_resp.raise_for_status()
    loc_json = loc_resp.json()

    dash_resp = httpx.get(dashboard_health_url, timeout=10.0)
    dash_resp.raise_for_status()

    # 2. Query PostgreSQL marts directly
    with get_connection(settings) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) FROM marts.fact_job_posting WHERE NOT is_cross_source_duplicate"
        )
        sql_total = int(cur.fetchone()[0])

        cur.execute(
            """
            SELECT COUNT(*)
            FROM marts.fact_job_posting
            WHERE NOT is_cross_source_duplicate AND salary_is_disclosed
            """
        )
        sql_disclosed = int(cur.fetchone()[0])

        cur.execute(
            """
            SELECT ds.skill_name, COUNT(DISTINCT f.job_key) AS cnt
            FROM marts.fact_job_posting f
            INNER JOIN marts.bridge_job_skill bs ON bs.job_key = f.job_key
            INNER JOIN marts.dim_skill ds ON ds.skill_key = bs.skill_key
            WHERE NOT f.is_cross_source_duplicate
            GROUP BY ds.skill_name
            ORDER BY cnt DESC, ds.skill_name ASC
            LIMIT 10
            """
        )
        sql_top_skills = [(r[0], int(r[1])) for r in cur.fetchall()]

        cur.execute(
            """
            SELECT dl.city, COUNT(*) AS cnt
            FROM marts.fact_job_posting f
            INNER JOIN marts.dim_location dl ON dl.location_key = f.location_key
            WHERE NOT f.is_cross_source_duplicate
            GROUP BY dl.city
            ORDER BY cnt DESC, dl.city ASC
            """
        )
        sql_locations = [(r[0], int(r[1])) for r in cur.fetchall()]

    # 3. Assert exact match
    api_top_skills = [(s["skill_name"], s["job_count"]) for s in skills_json["top_skills"]]
    api_locations = [(loc["city"], loc["job_count"]) for loc in loc_json["locations"]]

    assert health_json["status"] == "ok", f"Unexpected health: {health_json}"
    assert health_json["total_jobs"] == sql_total
    assert jobs_json["total"] == sql_total
    assert skills_json["total_jobs"] == sql_total
    assert salary_json["total_jobs"] == sql_total
    assert salary_json["disclosed_count"] == sql_disclosed
    assert loc_json["total_jobs"] == sql_total
    assert api_top_skills == sql_top_skills, f"{api_top_skills} != {sql_top_skills}"
    assert api_locations == sql_locations, f"{api_locations} != {sql_locations}"
    assert dash_resp.text.strip() == "ok"

    print(
        f"RECONCILE PASS: total_jobs={sql_total}, disclosed_salary={sql_disclosed}, "
        f"top_skills_matched={len(sql_top_skills)}, locations_matched={len(sql_locations)}, "
        f"last_updated_at={health_json['last_updated_at']}, dashboard_health=ok"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
