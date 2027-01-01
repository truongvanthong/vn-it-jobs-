from datetime import UTC, date, datetime

from fastapi.testclient import TestClient

from src.api.main import app, get_repository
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


class FakeWarehouseRepository:
    """Offline mock repository for FastAPI endpoint contract tests."""

    def get_health(self) -> HealthResponse:
        return HealthResponse(
            status="ok",
            database_ok=True,
            warehouse_ready=True,
            total_jobs=2,
            last_updated_at=datetime(2026, 12, 31, 12, 0, tzinfo=UTC),
        )

    def list_jobs(self, **kwargs: object) -> PaginatedJobsResponse:
        return PaginatedJobsResponse(
            total=1,
            page=int(kwargs.get("page", 1)),
            page_size=int(kwargs.get("page_size", 20)),
            total_pages=1,
            items=[
                JobItem(
                    job_key="abc123",
                    source="smartrecruiters",
                    source_job_id="Grab:1",
                    title="Senior Data Engineer",
                    company="Grab",
                    city="Ho Chi Minh City",
                    region="South",
                    country="Vietnam",
                    is_remote=False,
                    role_category="data",
                    seniority_level="senior",
                    employment_type="full_time",
                    salary_raw=None,
                    salary_min_vnd_monthly=None,
                    salary_max_vnd_monthly=None,
                    salary_is_disclosed=False,
                    is_cross_source_duplicate=False,
                    is_active=True,
                    first_seen_date=date(2026, 12, 31),
                    last_seen_date=date(2026, 12, 31),
                    skills=["Python", "SQL", "dbt"],
                    url="https://jobs.smartrecruiters.com/Grab/1",
                )
            ],
        )

    def get_skills_stats(self, **kwargs: object) -> SkillsStatsResponse:
        return SkillsStatsResponse(
            total_jobs=2,
            last_updated_at=datetime(2026, 12, 31, 12, 0, tzinfo=UTC),
            top_skills=[
                SkillStatItem(
                    skill_name="Python", skill_category="language", job_count=2, share_pct=100.0
                )
            ],
            weekly_trends=[
                WeeklySkillTrendItem(
                    week_start_date=date(2026, 12, 28), skill_name="Python", job_count=2
                )
            ],
        )

    def get_salary_stats(self, **kwargs: object) -> SalaryStatsResponse:
        return SalaryStatsResponse(
            total_jobs=2,
            disclosed_count=1,
            disclosed_pct=50.0,
            fx_rate_date=date(2026, 12, 31),
            last_updated_at=datetime(2026, 12, 31, 12, 0, tzinfo=UTC),
            overall_summary=SalarySummary(
                min_vnd_monthly=50_000_000.0,
                p25_vnd_monthly=60_000_000.0,
                median_vnd_monthly=60_000_000.0,
                p75_vnd_monthly=60_000_000.0,
                max_vnd_monthly=70_000_000.0,
            ),
            by_role=[
                SalaryGroupStat(
                    group_name="data",
                    total_jobs=2,
                    disclosed_count=1,
                    median_vnd_monthly=60_000_000.0,
                    min_vnd_monthly=50_000_000.0,
                    max_vnd_monthly=70_000_000.0,
                )
            ],
            by_seniority=[],
            disclosed_jobs=[
                DisclosedJobSalary(
                    job_key="def456",
                    source="jobicy",
                    title="Data Engineer",
                    company="RemoteCo",
                    city="Remote (Vietnam)",
                    is_remote=True,
                    role_category="data",
                    seniority_level="senior",
                    salary_raw="2,000 - 2,800 USD (monthly)",
                    salary_min_vnd_monthly=50_000_000.0,
                    salary_max_vnd_monthly=70_000_000.0,
                    salary_mid_vnd_monthly=60_000_000.0,
                )
            ],
        )

    def get_locations_stats(self, **kwargs: object) -> LocationsStatsResponse:
        return LocationsStatsResponse(
            total_jobs=2,
            last_updated_at=datetime(2026, 12, 31, 12, 0, tzinfo=UTC),
            locations=[
                LocationStatItem(
                    city="Ho Chi Minh City",
                    region="South",
                    country="Vietnam",
                    is_remote=False,
                    job_count=1,
                    share_pct=50.0,
                    disclosed_salary_count=0,
                )
            ],
        )


def _client() -> TestClient:
    app.dependency_overrides[get_repository] = lambda: FakeWarehouseRepository()
    return TestClient(app)


def test_health_endpoint() -> None:
    resp = _client().get("/health", headers={"Origin": "https://vn-it-jobs.vercel.app"})
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "*"
    body = resp.json()
    assert body["status"] == "ok"
    assert body["total_jobs"] == 2


def test_jobs_endpoint_filters_and_pagination() -> None:
    resp = _client().get("/jobs?city=Ho+Chi+Minh+City&page=1&page_size=10")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["skills"] == ["Python", "SQL", "dbt"]


def test_stats_endpoints() -> None:
    client = _client()

    skills = client.get("/stats/skills?limit=10")
    assert skills.status_code == 200
    assert skills.json()["top_skills"][0]["skill_name"] == "Python"

    salary = client.get("/stats/salary")
    assert salary.status_code == 200
    assert salary.json()["disclosed_count"] == 1
    assert salary.json()["total_jobs"] == 2

    locations = client.get("/stats/locations")
    assert locations.status_code == 200
    assert locations.json()["locations"][0]["city"] == "Ho Chi Minh City"
