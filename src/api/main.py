from typing import Annotated

from fastapi import Depends, FastAPI, Query

from src.api.repository import WarehouseRepository
from src.api.schemas import (
    HealthResponse,
    LocationsStatsResponse,
    PaginatedJobsResponse,
    SalaryStatsResponse,
    SkillsStatsResponse,
)
from src.config import Settings

app = FastAPI(
    title="VN IT Job Market Data Platform API",
    version="0.1.0",
    description="REST API serving Vietnam IT job market analytics from PostgreSQL marts.",
)


def get_repository() -> WarehouseRepository:
    return WarehouseRepository(Settings())


RepoDep = Annotated[WarehouseRepository, Depends(get_repository)]


@app.get("/health", response_model=HealthResponse)
def health(repo: RepoDep) -> HealthResponse:
    return repo.get_health()


@app.get("/jobs", response_model=PaginatedJobsResponse)
def list_jobs(
    repo: RepoDep,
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
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedJobsResponse:
    return repo.list_jobs(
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
        page=page,
        page_size=page_size,
    )


@app.get("/stats/skills", response_model=SkillsStatsResponse)
def stats_skills(
    repo: RepoDep,
    limit: int = Query(default=20, ge=1, le=100),
    category: str | None = None,
    country: str | None = None,
    is_remote: bool | None = None,
    role_category: str | None = None,
) -> SkillsStatsResponse:
    return repo.get_skills_stats(
        limit=limit,
        category=category,
        country=country,
        is_remote=is_remote,
        role_category=role_category,
    )


@app.get("/stats/salary", response_model=SalaryStatsResponse)
def stats_salary(
    repo: RepoDep,
    country: str | None = None,
    is_remote: bool | None = None,
    role_category: str | None = None,
    seniority_level: str | None = None,
) -> SalaryStatsResponse:
    return repo.get_salary_stats(
        country=country,
        is_remote=is_remote,
        role_category=role_category,
        seniority_level=seniority_level,
    )


@app.get("/stats/locations", response_model=LocationsStatsResponse)
def stats_locations(
    repo: RepoDep,
    country: str | None = None,
    is_remote: bool | None = None,
) -> LocationsStatsResponse:
    return repo.get_locations_stats(country=country, is_remote=is_remote)
