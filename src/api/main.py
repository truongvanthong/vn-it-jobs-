from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query

from src.api.repository import WarehouseRepository
from src.api.schemas import (
    HealthResponse,
    LocationsStatsResponse,
    PaginatedJobsResponse,
    SalaryStatsResponse,
    SkillsStatsResponse,
)
from src.config import Settings, load_yaml_config
from src.parsing.skills import SkillExtractor
from src.rag.advisor import SkillGapAdvisor
from src.rag.gemini_client import GeminiRagClient
from src.rag.qdrant_store import QdrantJobStore
from src.rag.schemas import RagStatusResponse, SkillGapRequest, SkillGapResponse

app = FastAPI(
    title="VN IT Job Market Data Platform API",
    version="0.2.0",
    description="REST API serving Vietnam IT job market analytics and RAG CV skill-gap advisor.",
)


def get_settings() -> Settings:
    return Settings()


def get_repository(settings: Annotated[Settings, Depends(get_settings)]) -> WarehouseRepository:
    return WarehouseRepository(settings)


def get_rag_advisor(settings: Annotated[Settings, Depends(get_settings)]) -> SkillGapAdvisor:
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=503,
            detail="RAG is not configured: missing GEMINI_API_KEY.",
        )
    if not settings.qdrant_url:
        raise HTTPException(
            status_code=503,
            detail="RAG is not configured: missing QDRANT_URL.",
        )
    extractor = SkillExtractor(load_yaml_config("skills.yaml"))
    llm_client = GeminiRagClient(
        api_key=settings.gemini_api_key,
        embedding_model=settings.gemini_embedding_model,
        generation_model=settings.gemini_model,
    )
    store = QdrantJobStore(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key,
        collection_name=settings.qdrant_collection,
    )
    return SkillGapAdvisor(skill_extractor=extractor, llm_client=llm_client, vector_store=store)


RepoDep = Annotated[WarehouseRepository, Depends(get_repository)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
AdvisorDep = Annotated[SkillGapAdvisor, Depends(get_rag_advisor)]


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


@app.get("/rag/status", response_model=RagStatusResponse)
def rag_status(settings: SettingsDep) -> RagStatusResponse:
    gemini_ok = bool(settings.gemini_api_key and settings.gemini_api_key.strip())
    qdrant_ok = False
    vectors = 0
    detail: str | None = None
    if settings.qdrant_url:
        try:
            store = QdrantJobStore(
                url=settings.qdrant_url,
                api_key=settings.qdrant_api_key,
                collection_name=settings.qdrant_collection,
                timeout=5.0,
            )
            vectors = store.count_vectors()
            qdrant_ok = True
        except Exception as exc:
            detail = f"Qdrant unreachable: {exc}"
    else:
        detail = "QDRANT_URL not configured"

    return RagStatusResponse(
        enabled=gemini_ok and qdrant_ok and vectors > 0,
        gemini_configured=gemini_ok,
        qdrant_reachable=qdrant_ok,
        collection_name=settings.qdrant_collection,
        indexed_vectors=vectors,
        embedding_model=settings.gemini_embedding_model,
        generation_model=settings.gemini_model,
        detail=detail,
    )


@app.post("/rag/skill-gap", response_model=SkillGapResponse)
def rag_skill_gap(payload: SkillGapRequest, advisor: AdvisorDep) -> SkillGapResponse:
    try:
        return advisor.analyze(payload)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"RAG analysis failed: {exc}",
        ) from exc
