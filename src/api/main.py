from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from src.api.repository import WarehouseRepository
from src.api.schemas import (
    HealthResponse,
    LocationsStatsResponse,
    PaginatedJobsResponse,
    SalaryStatsResponse,
    SkillsStatsResponse,
)
from src.config import Settings, load_yaml_config
from src.ingestion.pii import scrub_text_pii
from src.parsing.cv_reader import MAX_CV_FILE_BYTES, parse_cv_upload
from src.parsing.skills import SkillExtractor
from src.rag.advisor import SkillGapAdvisor
from src.rag.gemini_client import GeminiRagClient
from src.rag.qdrant_store import build_vector_store
from src.rag.schemas import (
    ParsedCVResponse,
    RagStatusResponse,
    SkillGapRequest,
    SkillGapResponse,
)

app = FastAPI(
    title="VN IT Job Market Data Platform API",
    version="0.3.0",
    description=(
        "REST API serving Vietnam IT job market analytics and RAG CV skill-gap advisor "
        "(supports PDF/DOCX/TXT/MD CV upload with in-memory PII redaction)."
    ),
)

_cors_raw = Settings().cors_origins.strip()
_cors_list = ["*"] if _cors_raw == "*" else [o.strip() for o in _cors_raw.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


def get_settings() -> Settings:
    return Settings()


def get_skill_extractor() -> SkillExtractor:
    return SkillExtractor(load_yaml_config("skills.yaml"))


def get_repository(settings: Annotated[Settings, Depends(get_settings)]) -> WarehouseRepository:
    return WarehouseRepository(settings)


def get_rag_advisor(
    settings: Annotated[Settings, Depends(get_settings)],
    extractor: Annotated[SkillExtractor, Depends(get_skill_extractor)],
) -> SkillGapAdvisor:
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
    llm_client = GeminiRagClient(
        api_key=settings.gemini_api_key,
        embedding_model=settings.gemini_embedding_model,
        generation_model=settings.gemini_model,
    )
    store = build_vector_store(settings)
    return SkillGapAdvisor(skill_extractor=extractor, llm_client=llm_client, vector_store=store)


RepoDep = Annotated[WarehouseRepository, Depends(get_repository)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
ExtractorDep = Annotated[SkillExtractor, Depends(get_skill_extractor)]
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
            store = build_vector_store(settings, timeout=5.0)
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


@app.post("/rag/parse-cv", response_model=ParsedCVResponse)
async def rag_parse_cv(
    extractor: ExtractorDep,
    file: Annotated[UploadFile, File(description="CV file (.pdf, .docx, .txt, .md, max 5 MB)")],
) -> ParsedCVResponse:
    raw_bytes = await file.read(MAX_CV_FILE_BYTES + 1)
    try:
        parsed = parse_cv_upload(
            filename=file.filename or "cv.txt",
            content=raw_bytes,
            skill_extractor=extractor,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return ParsedCVResponse(
        filename=parsed.filename,
        file_type=parsed.file_type,
        page_count=parsed.page_count,
        char_count=parsed.char_count,
        detected_skills=parsed.detected_skills,
        inferred_role_category=parsed.inferred_role_category,
        redacted_text=parsed.redacted_text,
    )


@app.post("/rag/skill-gap", response_model=SkillGapResponse)
def rag_skill_gap(payload: SkillGapRequest, advisor: AdvisorDep) -> SkillGapResponse:
    sanitized_request = payload.model_copy(update={"cv_text": scrub_text_pii(payload.cv_text)})
    try:
        return advisor.analyze(sanitized_request)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"RAG analysis failed: {exc}",
        ) from exc


@app.post("/rag/skill-gap-file", response_model=SkillGapResponse)
async def rag_skill_gap_file(
    advisor: AdvisorDep,
    extractor: ExtractorDep,
    file: Annotated[UploadFile, File(description="CV file (.pdf, .docx, .txt, .md, max 5 MB)")],
    target_role: Annotated[str | None, Form()] = None,
    city: Annotated[str | None, Form()] = None,
    is_remote: Annotated[bool | None, Form()] = None,
    top_k: Annotated[int, Form(ge=1, le=20)] = 8,
) -> SkillGapResponse:
    raw_bytes = await file.read(MAX_CV_FILE_BYTES + 1)
    try:
        parsed = parse_cv_upload(
            filename=file.filename or "cv.txt",
            content=raw_bytes,
            skill_extractor=extractor,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    req = SkillGapRequest(
        cv_text=parsed.redacted_text,
        target_role=target_role or parsed.inferred_role_category,
        city=city,
        is_remote=is_remote,
        top_k=top_k,
    )
    try:
        return advisor.analyze(req)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"RAG analysis failed: {exc}",
        ) from exc
