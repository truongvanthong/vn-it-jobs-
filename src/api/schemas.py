from datetime import date, datetime

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    database_ok: bool
    warehouse_ready: bool
    total_jobs: int
    last_updated_at: datetime | None


class JobItem(BaseModel):
    job_key: str
    source: str
    source_job_id: str
    title: str
    company: str
    city: str
    region: str
    country: str
    is_remote: bool
    role_category: str
    seniority_level: str
    employment_type: str | None
    salary_raw: str | None
    salary_min_vnd_monthly: float | None
    salary_max_vnd_monthly: float | None
    salary_is_disclosed: bool
    is_cross_source_duplicate: bool
    is_active: bool
    first_seen_date: date
    last_seen_date: date
    skills: list[str]
    url: str


class PaginatedJobsResponse(BaseModel):
    total: int
    page: int
    page_size: int
    total_pages: int
    items: list[JobItem]


class SkillStatItem(BaseModel):
    skill_name: str
    skill_category: str
    job_count: int
    share_pct: float


class WeeklySkillTrendItem(BaseModel):
    week_start_date: date
    skill_name: str
    job_count: int


class SkillsStatsResponse(BaseModel):
    total_jobs: int
    last_updated_at: datetime | None
    top_skills: list[SkillStatItem]
    weekly_trends: list[WeeklySkillTrendItem]


class SalarySummary(BaseModel):
    min_vnd_monthly: float | None
    p25_vnd_monthly: float | None
    median_vnd_monthly: float | None
    p75_vnd_monthly: float | None
    max_vnd_monthly: float | None


class SalaryGroupStat(BaseModel):
    group_name: str
    total_jobs: int
    disclosed_count: int
    median_vnd_monthly: float | None
    min_vnd_monthly: float | None
    max_vnd_monthly: float | None


class DisclosedJobSalary(BaseModel):
    job_key: str
    source: str
    title: str
    company: str
    city: str
    is_remote: bool
    role_category: str
    seniority_level: str
    salary_raw: str | None
    salary_min_vnd_monthly: float | None
    salary_max_vnd_monthly: float | None
    salary_mid_vnd_monthly: float | None


class SalaryStatsResponse(BaseModel):
    total_jobs: int
    disclosed_count: int
    disclosed_pct: float
    fx_rate_date: date | None
    last_updated_at: datetime | None
    overall_summary: SalarySummary
    by_role: list[SalaryGroupStat]
    by_seniority: list[SalaryGroupStat]
    disclosed_jobs: list[DisclosedJobSalary]


class LocationStatItem(BaseModel):
    city: str
    region: str
    country: str
    is_remote: bool
    job_count: int
    share_pct: float
    disclosed_salary_count: int


class LocationsStatsResponse(BaseModel):
    total_jobs: int
    last_updated_at: datetime | None
    locations: list[LocationStatItem]
