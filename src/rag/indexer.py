import logging
from dataclasses import dataclass
from typing import Any

from src.config import Settings
from src.db.connection import get_connection
from src.parsing.skills import strip_html
from src.rag.gemini_client import GeminiRagClient, LLMClientProtocol
from src.rag.qdrant_store import VectorStoreProtocol, build_vector_store, job_key_to_point_id

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IndexSummary:
    total_active_jobs: int
    embedded_count: int
    skipped_unchanged_count: int
    collection_total_vectors: int


def _extract_jd_snippet(source: str, payload: dict[str, Any], max_chars: int = 700) -> str:
    if source == "smartrecruiters":
        sections = (payload.get("jobAd") or {}).get("sections") or {}
        raw_text = " ".join(
            [
                str((sections.get("jobDescription") or {}).get("text") or ""),
                str((sections.get("qualifications") or {}).get("text") or ""),
            ]
        )
    elif source == "jobicy":
        raw_text = " ".join(
            [
                str(payload.get("jobExcerpt") or ""),
                str(payload.get("jobDescription") or ""),
            ]
        )
    else:
        raw_text = str(payload.get("description") or "")

    cleaned = strip_html(raw_text)
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[:max_chars].rsplit(" ", 1)[0] + "..."


def build_job_embedding_text(job_payload: dict[str, Any]) -> str:
    """Build compact, high-signal text document for embedding a job posting."""
    skills_str = ", ".join(job_payload.get("skills") or []) or "Not specified"
    work_mode = "Remote" if job_payload.get("is_remote") else "On-site"
    return (
        f"Title: {job_payload['title']}\n"
        f"Company: {job_payload['company']}\n"
        f"Role: {job_payload['role_category']} | Seniority: {job_payload['seniority_level']}\n"
        f"Location: {job_payload['city']}, {job_payload['country']} ({work_mode})\n"
        f"Skills: {skills_str}\n"
        f"Summary: {job_payload.get('snippet', '')}"
    )


def fetch_jobs_for_indexing(settings: Settings) -> list[dict[str, Any]]:
    """Fetch active, deduplicated job postings from marts joined with latest raw payload."""
    with get_connection(settings) as conn, conn.cursor() as cur:
        cur.execute(
            """
            WITH latest_raw AS (
                SELECT DISTINCT ON (source, source_job_id)
                    source,
                    source_job_id,
                    payload
                FROM raw.job_postings_raw
                ORDER BY source, source_job_id, scraped_at DESC, raw_id DESC
            )
            SELECT
                f.job_key,
                f.source,
                f.source_job_id,
                f.title,
                dc.company_name_display,
                dl.city,
                dl.country,
                dl.is_remote,
                f.role_category,
                f.seniority_level,
                f.url,
                f.content_hash,
                COALESCE(
                    (
                        SELECT ARRAY_AGG(ds.skill_name ORDER BY ds.skill_name)
                        FROM marts.bridge_job_skill bs
                        INNER JOIN marts.dim_skill ds ON ds.skill_key = bs.skill_key
                        WHERE bs.job_key = f.job_key
                    ),
                    ARRAY[]::text[]
                ) AS skills,
                lr.payload
            FROM marts.fact_job_posting f
            INNER JOIN marts.dim_company dc ON dc.company_key = f.company_key
            INNER JOIN marts.dim_location dl ON dl.location_key = f.location_key
            LEFT JOIN latest_raw lr
                ON lr.source = f.source AND lr.source_job_id = f.source_job_id
            WHERE NOT f.is_cross_source_duplicate
              AND f.is_active
            ORDER BY f.job_key
            """
        )
        rows = cur.fetchall()

    jobs: list[dict[str, Any]] = []
    for r in rows:
        raw_payload = r[13] if isinstance(r[13], dict) else {}
        jobs.append(
            {
                "job_key": r[0],
                "source": r[1],
                "source_job_id": r[2],
                "title": r[3],
                "company": r[4],
                "city": r[5],
                "country": r[6],
                "is_remote": bool(r[7]),
                "role_category": r[8],
                "seniority_level": r[9],
                "url": r[10],
                "content_hash": r[11],
                "skills": list(r[12] or []),
                "snippet": _extract_jd_snippet(r[1], raw_payload),
            }
        )
    return jobs


def index_jobs_to_qdrant(
    jobs: list[dict[str, Any]],
    llm_client: LLMClientProtocol,
    vector_store: VectorStoreProtocol,
    force_reindex: bool = False,
) -> IndexSummary:
    """Incrementally embed and upsert only new or modified job postings into Qdrant."""
    vector_store.ensure_collection()
    if not jobs:
        return IndexSummary(0, 0, 0, vector_store.count_vectors())

    point_ids = [job_key_to_point_id(j["job_key"]) for j in jobs]
    existing_hashes = {} if force_reindex else vector_store.get_existing_hashes(point_ids)

    to_embed_ids: list[str] = []
    to_embed_payloads: list[dict[str, Any]] = []
    to_embed_texts: list[str] = []

    for pid, job in zip(point_ids, jobs, strict=True):
        if not force_reindex and existing_hashes.get(pid) == job["content_hash"]:
            continue
        to_embed_ids.append(pid)
        to_embed_payloads.append(job)
        to_embed_texts.append(build_job_embedding_text(job))

    # Embed and persist in checkpoints so partial progress survives free-tier quota resets
    checkpoint_size = 45
    for idx in range(0, len(to_embed_texts), checkpoint_size):
        chunk_ids = to_embed_ids[idx : idx + checkpoint_size]
        chunk_payloads = to_embed_payloads[idx : idx + checkpoint_size]
        chunk_texts = to_embed_texts[idx : idx + checkpoint_size]
        vectors = llm_client.embed_documents(chunk_texts)
        vector_store.upsert_points(chunk_ids, vectors, chunk_payloads)
        logger.info(
            "Checkpointed %d/%d job embeddings into %s",
            min(idx + checkpoint_size, len(to_embed_texts)),
            len(to_embed_texts),
            vector_store.collection_name,
        )

    skipped = len(jobs) - len(to_embed_ids)
    total_vectors = vector_store.count_vectors()
    logger.info(
        "Qdrant RAG indexing complete: active=%d, embedded=%d, skipped=%d, total_vectors=%d",
        len(jobs),
        len(to_embed_ids),
        skipped,
        total_vectors,
    )
    return IndexSummary(
        total_active_jobs=len(jobs),
        embedded_count=len(to_embed_ids),
        skipped_unchanged_count=skipped,
        collection_total_vectors=total_vectors,
    )


def run_rag_indexing(settings: Settings, force_reindex: bool = False) -> IndexSummary:
    if not settings.gemini_api_key:
        raise ValueError("GEMINI_API_KEY is not set")
    if not settings.qdrant_url:
        raise ValueError("QDRANT_URL is not set")

    jobs = fetch_jobs_for_indexing(settings)
    llm_client = GeminiRagClient(
        api_key=settings.gemini_api_key,
        embedding_model=settings.gemini_embedding_model,
        generation_model=settings.gemini_model,
    )
    store = build_vector_store(settings)
    return index_jobs_to_qdrant(jobs, llm_client, store, force_reindex=force_reindex)
