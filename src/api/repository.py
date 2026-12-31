import math
from datetime import datetime
from typing import Any

from src.api.schemas import (
    DisclosedJobSalary,
    HealthResponse,
    JobItem,
    LocationsStatsResponse,
    LocationStatItem,
    PaginatedJobsResponse,
    SalaryGroupStat,
    SalaryStatsResponse,
    SalarySummary,
    SkillsStatsResponse,
    SkillStatItem,
    WeeklySkillTrendItem,
)
from src.config import Settings
from src.db.connection import get_connection


def _to_float(val: Any) -> float | None:
    return float(val) if val is not None else None


class WarehouseRepository:
    """Read-only SQL query layer over marts star schema and ops.pipeline_runs."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _get_last_updated_at(self, cur: Any) -> datetime | None:
        cur.execute(
            """
            SELECT COALESCE(
                (SELECT MAX(finished_at) FROM ops.pipeline_runs WHERE status = 'success'),
                (SELECT MAX(updated_at) FROM marts.fact_job_posting)
            )
            """
        )
        row = cur.fetchone()
        return row[0] if row else None

    def get_health(self) -> HealthResponse:
        with get_connection(self._settings) as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = 'marts' AND table_name = 'fact_job_posting'
                )
                """
            )
            warehouse_ready = bool(cur.fetchone()[0])
            total_jobs = 0
            last_updated: datetime | None = None
            if warehouse_ready:
                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM marts.fact_job_posting
                    WHERE NOT is_cross_source_duplicate
                    """
                )
                total_jobs = int(cur.fetchone()[0])
                last_updated = self._get_last_updated_at(cur)

        return HealthResponse(
            status="ok" if warehouse_ready else "degraded",
            database_ok=True,
            warehouse_ready=warehouse_ready,
            total_jobs=total_jobs,
            last_updated_at=last_updated,
        )

    def _build_fact_filters(
        self,
        *,
        source: str | None = None,
        city: str | None = None,
        country: str | None = None,
        is_remote: bool | None = None,
        role_category: str | None = None,
        seniority_level: str | None = None,
        skill: str | None = None,
        salary_disclosed: bool | None = None,
        q: str | None = None,
        include_duplicates: bool = False,
    ) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        params: list[Any] = []

        if not include_duplicates:
            clauses.append("NOT f.is_cross_source_duplicate")
        if source:
            clauses.append("f.source = %s")
            params.append(source)
        if city:
            clauses.append("dl.city = %s")
            params.append(city)
        if country:
            clauses.append("dl.country = %s")
            params.append(country)
        if is_remote is not None:
            clauses.append("dl.is_remote = %s")
            params.append(is_remote)
        if role_category:
            clauses.append("f.role_category = %s")
            params.append(role_category)
        if seniority_level:
            clauses.append("f.seniority_level = %s")
            params.append(seniority_level)
        if salary_disclosed is not None:
            clauses.append("f.salary_is_disclosed = %s")
            params.append(salary_disclosed)
        if q:
            clauses.append("(f.title ILIKE %s OR dc.company_name_display ILIKE %s)")
            like_val = f"%{q.strip()}%"
            params.extend([like_val, like_val])
        if skill:
            clauses.append(
                """
                EXISTS (
                    SELECT 1
                    FROM marts.bridge_job_skill bs
                    INNER JOIN marts.dim_skill ds ON ds.skill_key = bs.skill_key
                    WHERE bs.job_key = f.job_key
                      AND LOWER(ds.skill_name) = LOWER(%s)
                )
                """
            )
            params.append(skill.strip())

        where_sql = "WHERE " + " AND ".join(clauses) if clauses else ""
        return where_sql, params

    def list_jobs(
        self,
        *,
        source: str | None = None,
        city: str | None = None,
        country: str | None = None,
        is_remote: bool | None = None,
        role_category: str | None = None,
        seniority_level: str | None = None,
        skill: str | None = None,
        salary_disclosed: bool | None = None,
        q: str | None = None,
        include_duplicates: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedJobsResponse:
        where_sql, params = self._build_fact_filters(
            source=source,
            city=city,
            country=country,
            is_remote=is_remote,
            role_category=role_category,
            seniority_level=seniority_level,
            skill=skill,
            salary_disclosed=salary_disclosed,
            q=q,
            include_duplicates=include_duplicates,
        )
        offset = (page - 1) * page_size

        with get_connection(self._settings) as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT COUNT(*)
                FROM marts.fact_job_posting f
                INNER JOIN marts.dim_company dc ON dc.company_key = f.company_key
                INNER JOIN marts.dim_location dl ON dl.location_key = f.location_key
                {where_sql}
                """,
                params,
            )
            total = int(cur.fetchone()[0])

            cur.execute(
                f"""
                SELECT
                    f.job_key,
                    f.source,
                    f.source_job_id,
                    f.title,
                    dc.company_name_display,
                    dl.city,
                    dl.region,
                    dl.country,
                    dl.is_remote,
                    f.role_category,
                    f.seniority_level,
                    f.employment_type,
                    f.salary_raw,
                    f.salary_min_vnd_monthly,
                    f.salary_max_vnd_monthly,
                    f.salary_is_disclosed,
                    f.is_cross_source_duplicate,
                    f.is_active,
                    d_first.full_date AS first_seen_date,
                    d_last.full_date AS last_seen_date,
                    COALESCE(
                        (
                            SELECT ARRAY_AGG(ds.skill_name ORDER BY ds.skill_name)
                            FROM marts.bridge_job_skill bs
                            INNER JOIN marts.dim_skill ds ON ds.skill_key = bs.skill_key
                            WHERE bs.job_key = f.job_key
                        ),
                        ARRAY[]::text[]
                    ) AS skills,
                    f.url
                FROM marts.fact_job_posting f
                INNER JOIN marts.dim_company dc ON dc.company_key = f.company_key
                INNER JOIN marts.dim_location dl ON dl.location_key = f.location_key
                INNER JOIN marts.dim_date d_first ON d_first.date_key = f.first_seen_date_key
                INNER JOIN marts.dim_date d_last ON d_last.date_key = f.last_seen_date_key
                {where_sql}
                ORDER BY f.last_seen_date_key DESC, f.job_key ASC
                LIMIT %s OFFSET %s
                """,
                [*params, page_size, offset],
            )
            rows = cur.fetchall()

        items = [
            JobItem(
                job_key=r[0],
                source=r[1],
                source_job_id=r[2],
                title=r[3],
                company=r[4],
                city=r[5],
                region=r[6],
                country=r[7],
                is_remote=bool(r[8]),
                role_category=r[9],
                seniority_level=r[10],
                employment_type=r[11],
                salary_raw=r[12],
                salary_min_vnd_monthly=_to_float(r[13]),
                salary_max_vnd_monthly=_to_float(r[14]),
                salary_is_disclosed=bool(r[15]),
                is_cross_source_duplicate=bool(r[16]),
                is_active=bool(r[17]),
                first_seen_date=r[18],
                last_seen_date=r[19],
                skills=list(r[20] or []),
                url=r[21],
            )
            for r in rows
        ]
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return PaginatedJobsResponse(
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            items=items,
        )

    def get_skills_stats(
        self,
        *,
        limit: int = 20,
        category: str | None = None,
        country: str | None = None,
        is_remote: bool | None = None,
        role_category: str | None = None,
    ) -> SkillsStatsResponse:
        where_sql, params = self._build_fact_filters(
            country=country,
            is_remote=is_remote,
            role_category=role_category,
        )

        with get_connection(self._settings) as conn, conn.cursor() as cur:
            last_updated = self._get_last_updated_at(cur)

            cur.execute(
                f"""
                SELECT COUNT(*)
                FROM marts.fact_job_posting f
                INNER JOIN marts.dim_location dl ON dl.location_key = f.location_key
                {where_sql}
                """,
                params,
            )
            total_jobs = int(cur.fetchone()[0])

            cat_clause = "AND ds.skill_category = %s" if category else ""
            cat_params = [category] if category else []

            cur.execute(
                f"""
                SELECT
                    ds.skill_name,
                    ds.skill_category,
                    COUNT(DISTINCT f.job_key) AS job_count
                FROM marts.fact_job_posting f
                INNER JOIN marts.dim_location dl ON dl.location_key = f.location_key
                INNER JOIN marts.bridge_job_skill bs ON bs.job_key = f.job_key
                INNER JOIN marts.dim_skill ds ON ds.skill_key = bs.skill_key
                {where_sql}
                {cat_clause}
                GROUP BY ds.skill_name, ds.skill_category
                ORDER BY job_count DESC, ds.skill_name ASC
                LIMIT %s
                """,
                [*params, *cat_params, limit],
            )
            top_rows = cur.fetchall()

            top_skills = [
                SkillStatItem(
                    skill_name=r[0],
                    skill_category=r[1],
                    job_count=int(r[2]),
                    share_pct=round((int(r[2]) / total_jobs) * 100.0, 2) if total_jobs > 0 else 0.0,
                )
                for r in top_rows
            ]

            trend_skill_names = [s.skill_name for s in top_skills[:8]]
            weekly_trends: list[WeeklySkillTrendItem] = []
            if trend_skill_names:
                cur.execute(
                    f"""
                    SELECT
                        dd.week_start_date,
                        ds.skill_name,
                        COUNT(DISTINCT f.job_key) AS job_count
                    FROM marts.fact_job_posting f
                    INNER JOIN marts.dim_location dl ON dl.location_key = f.location_key
                    INNER JOIN marts.dim_date dd ON dd.date_key = f.posted_date_key
                    INNER JOIN marts.bridge_job_skill bs ON bs.job_key = f.job_key
                    INNER JOIN marts.dim_skill ds ON ds.skill_key = bs.skill_key
                    {where_sql}
                    AND ds.skill_name = ANY(%s)
                    GROUP BY dd.week_start_date, ds.skill_name
                    ORDER BY dd.week_start_date ASC, job_count DESC, ds.skill_name ASC
                    """,
                    [*params, trend_skill_names],
                )
                weekly_trends = [
                    WeeklySkillTrendItem(
                        week_start_date=r[0],
                        skill_name=r[1],
                        job_count=int(r[2]),
                    )
                    for r in cur.fetchall()
                ]

        return SkillsStatsResponse(
            total_jobs=total_jobs,
            last_updated_at=last_updated,
            top_skills=top_skills,
            weekly_trends=weekly_trends,
        )

    def get_salary_stats(
        self,
        *,
        country: str | None = None,
        is_remote: bool | None = None,
        role_category: str | None = None,
        seniority_level: str | None = None,
    ) -> SalaryStatsResponse:
        where_sql, params = self._build_fact_filters(
            country=country,
            is_remote=is_remote,
            role_category=role_category,
            seniority_level=seniority_level,
        )

        mid_expr = (
            "(COALESCE(f.salary_min_vnd_monthly, f.salary_max_vnd_monthly) + "
            "COALESCE(f.salary_max_vnd_monthly, f.salary_min_vnd_monthly)) / 2.0"
        )

        with get_connection(self._settings) as conn, conn.cursor() as cur:
            last_updated = self._get_last_updated_at(cur)

            cur.execute(
                f"""
                SELECT
                    COUNT(*) AS total_jobs,
                    COUNT(*) FILTER (WHERE f.salary_is_disclosed) AS disclosed_count,
                    MAX(f.fx_rate_date) AS fx_rate_date,
                    MIN(f.salary_min_vnd_monthly) FILTER (WHERE f.salary_is_disclosed),
                    PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY {mid_expr})
                        FILTER (WHERE f.salary_is_disclosed),
                    PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY {mid_expr})
                        FILTER (WHERE f.salary_is_disclosed),
                    PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY {mid_expr})
                        FILTER (WHERE f.salary_is_disclosed),
                    MAX(f.salary_max_vnd_monthly) FILTER (WHERE f.salary_is_disclosed)
                FROM marts.fact_job_posting f
                INNER JOIN marts.dim_location dl ON dl.location_key = f.location_key
                {where_sql}
                """,
                params,
            )
            ov = cur.fetchone()
            total_jobs = int(ov[0])
            disclosed_count = int(ov[1])
            fx_rate_date = ov[2]
            summary = SalarySummary(
                min_vnd_monthly=_to_float(ov[3]),
                p25_vnd_monthly=_to_float(ov[4]),
                median_vnd_monthly=_to_float(ov[5]),
                p75_vnd_monthly=_to_float(ov[6]),
                max_vnd_monthly=_to_float(ov[7]),
            )

            cur.execute(
                f"""
                SELECT
                    f.role_category,
                    COUNT(*) AS total_jobs,
                    COUNT(*) FILTER (WHERE f.salary_is_disclosed) AS disclosed_count,
                    PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY {mid_expr})
                        FILTER (WHERE f.salary_is_disclosed),
                    MIN(f.salary_min_vnd_monthly) FILTER (WHERE f.salary_is_disclosed),
                    MAX(f.salary_max_vnd_monthly) FILTER (WHERE f.salary_is_disclosed)
                FROM marts.fact_job_posting f
                INNER JOIN marts.dim_location dl ON dl.location_key = f.location_key
                {where_sql}
                GROUP BY f.role_category
                ORDER BY disclosed_count DESC, total_jobs DESC, f.role_category ASC
                """,
                params,
            )
            by_role = [
                SalaryGroupStat(
                    group_name=r[0],
                    total_jobs=int(r[1]),
                    disclosed_count=int(r[2]),
                    median_vnd_monthly=_to_float(r[3]),
                    min_vnd_monthly=_to_float(r[4]),
                    max_vnd_monthly=_to_float(r[5]),
                )
                for r in cur.fetchall()
            ]

            cur.execute(
                f"""
                SELECT
                    f.seniority_level,
                    COUNT(*) AS total_jobs,
                    COUNT(*) FILTER (WHERE f.salary_is_disclosed) AS disclosed_count,
                    PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY {mid_expr})
                        FILTER (WHERE f.salary_is_disclosed),
                    MIN(f.salary_min_vnd_monthly) FILTER (WHERE f.salary_is_disclosed),
                    MAX(f.salary_max_vnd_monthly) FILTER (WHERE f.salary_is_disclosed)
                FROM marts.fact_job_posting f
                INNER JOIN marts.dim_location dl ON dl.location_key = f.location_key
                {where_sql}
                GROUP BY f.seniority_level
                ORDER BY disclosed_count DESC, total_jobs DESC, f.seniority_level ASC
                """,
                params,
            )
            by_seniority = [
                SalaryGroupStat(
                    group_name=r[0],
                    total_jobs=int(r[1]),
                    disclosed_count=int(r[2]),
                    median_vnd_monthly=_to_float(r[3]),
                    min_vnd_monthly=_to_float(r[4]),
                    max_vnd_monthly=_to_float(r[5]),
                )
                for r in cur.fetchall()
            ]

            disclosed_clause = (
                "AND f.salary_is_disclosed" if where_sql else "WHERE f.salary_is_disclosed"
            )
            cur.execute(
                f"""
                SELECT
                    f.job_key,
                    f.source,
                    f.title,
                    dc.company_name_display,
                    dl.city,
                    dl.is_remote,
                    f.role_category,
                    f.seniority_level,
                    f.salary_raw,
                    f.salary_min_vnd_monthly,
                    f.salary_max_vnd_monthly,
                    {mid_expr} AS salary_mid
                FROM marts.fact_job_posting f
                INNER JOIN marts.dim_company dc ON dc.company_key = f.company_key
                INNER JOIN marts.dim_location dl ON dl.location_key = f.location_key
                {where_sql}
                {disclosed_clause}
                ORDER BY salary_mid DESC NULLS LAST
                LIMIT 200
                """,
                params,
            )
            disclosed_jobs = [
                DisclosedJobSalary(
                    job_key=r[0],
                    source=r[1],
                    title=r[2],
                    company=r[3],
                    city=r[4],
                    is_remote=bool(r[5]),
                    role_category=r[6],
                    seniority_level=r[7],
                    salary_raw=r[8],
                    salary_min_vnd_monthly=_to_float(r[9]),
                    salary_max_vnd_monthly=_to_float(r[10]),
                    salary_mid_vnd_monthly=_to_float(r[11]),
                )
                for r in cur.fetchall()
            ]

        disclosed_pct = round((disclosed_count / total_jobs) * 100.0, 2) if total_jobs > 0 else 0.0
        return SalaryStatsResponse(
            total_jobs=total_jobs,
            disclosed_count=disclosed_count,
            disclosed_pct=disclosed_pct,
            fx_rate_date=fx_rate_date,
            last_updated_at=last_updated,
            overall_summary=summary,
            by_role=by_role,
            by_seniority=by_seniority,
            disclosed_jobs=disclosed_jobs,
        )

    def get_locations_stats(
        self,
        *,
        country: str | None = None,
        is_remote: bool | None = None,
    ) -> LocationsStatsResponse:
        where_sql, params = self._build_fact_filters(country=country, is_remote=is_remote)

        with get_connection(self._settings) as conn, conn.cursor() as cur:
            last_updated = self._get_last_updated_at(cur)

            cur.execute(
                f"""
                SELECT
                    dl.city,
                    dl.region,
                    dl.country,
                    dl.is_remote,
                    COUNT(*) AS job_count,
                    COUNT(*) FILTER (WHERE f.salary_is_disclosed) AS disclosed_salary_count
                FROM marts.fact_job_posting f
                INNER JOIN marts.dim_location dl ON dl.location_key = f.location_key
                {where_sql}
                GROUP BY dl.city, dl.region, dl.country, dl.is_remote
                ORDER BY job_count DESC, dl.city ASC
                """,
                params,
            )
            rows = cur.fetchall()

        total_jobs = sum(int(r[4]) for r in rows)
        locations = [
            LocationStatItem(
                city=r[0],
                region=r[1],
                country=r[2],
                is_remote=bool(r[3]),
                job_count=int(r[4]),
                share_pct=round((int(r[4]) / total_jobs) * 100.0, 2) if total_jobs > 0 else 0.0,
                disclosed_salary_count=int(r[5]),
            )
            for r in rows
        ]
        return LocationsStatsResponse(
            total_jobs=total_jobs,
            last_updated_at=last_updated,
            locations=locations,
        )
