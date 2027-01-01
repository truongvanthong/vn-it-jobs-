from pydantic import BaseModel, Field


class RagStatusResponse(BaseModel):
    enabled: bool
    gemini_configured: bool
    qdrant_reachable: bool
    collection_name: str
    indexed_vectors: int
    embedding_model: str
    generation_model: str
    detail: str | None = None


class ParsedCVResponse(BaseModel):
    filename: str
    file_type: str
    page_count: int | None
    char_count: int
    detected_skills: list[str]
    inferred_role_category: str | None
    redacted_text: str


class SkillGapRequest(BaseModel):
    cv_text: str = Field(min_length=5, max_length=12000)
    target_role: str | None = None
    city: str | None = None
    is_remote: bool | None = None
    top_k: int = Field(default=8, ge=1, le=20)


class MissingSkillItem(BaseModel):
    skill_name: str
    demand_count: int
    demand_share_pct: float
    supporting_job_indices: list[int]


class JobCitation(BaseModel):
    index: int
    job_key: str
    source: str
    title: str
    company: str
    city: str
    country: str
    is_remote: bool
    role_category: str
    seniority_level: str
    similarity_score: float
    job_skills: list[str]
    matched_skills: list[str]
    missing_skills: list[str]
    url: str


class SkillGapResponse(BaseModel):
    cv_skills: list[str]
    matched_skills: list[str]
    missing_skills: list[MissingSkillItem]
    retrieved_count: int
    model_used: str
    advice_markdown: str
    citations: list[JobCitation]
