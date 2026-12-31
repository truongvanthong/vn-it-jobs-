from typing import Any

from fastapi.testclient import TestClient

from src.api.main import app, get_rag_advisor
from src.config import load_yaml_config
from src.parsing.skills import SkillExtractor
from src.rag.advisor import SkillGapAdvisor
from src.rag.gemini_client import EMBEDDING_DIM, parse_retry_delay_seconds
from src.rag.indexer import index_jobs_to_qdrant
from src.rag.qdrant_store import QdrantJobStore
from src.rag.schemas import SkillGapRequest


class FakeLLMClient:
    embedding_model = "gemini-embedding-001"
    generation_model = "gemini-3.5-flash-lite"

    def __init__(self) -> None:
        self.embed_doc_calls = 0
        self.last_prompt = ""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.embed_doc_calls += 1
        return [[0.1, 0.2, 0.3] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [0.1, 0.2, 0.3]

    def generate_skill_gap_advice(self, prompt: str) -> str:
        self.last_prompt = prompt
        return "Ưu tiên học dbt [1][2] và Kubernetes [1]."


class InMemoryVectorStore:
    collection_name = "vn_it_jobs_test"

    def __init__(self) -> None:
        self.points: dict[str, tuple[list[float], dict[str, Any]]] = {}

    def ensure_collection(self) -> None:
        return None

    def get_existing_hashes(self, point_ids: list[str]) -> dict[str, str]:
        return {
            pid: str(self.points[pid][1]["content_hash"])
            for pid in point_ids
            if pid in self.points
        }

    def upsert_points(
        self, point_ids: list[str], vectors: list[list[float]], payloads: list[dict[str, Any]]
    ) -> None:
        for pid, vec, payload in zip(point_ids, vectors, payloads, strict=True):
            self.points[pid] = (vec, payload)

    def search(
        self,
        query_vector: list[float],
        limit: int = 8,
        role_category: str | None = None,
        city: str | None = None,
        is_remote: bool | None = None,
    ) -> list[tuple[float, dict[str, Any]]]:
        results = []
        for _, payload in self.points.values():
            if role_category and payload.get("role_category") != role_category:
                continue
            if city and payload.get("city") != city:
                continue
            if is_remote is not None and payload.get("is_remote") != is_remote:
                continue
            results.append((0.88, payload))
        return results[:limit]

    def count_vectors(self) -> int:
        return len(self.points)


def _sample_jobs() -> list[dict[str, Any]]:
    return [
        {
            "job_key": "job-1",
            "source": "smartrecruiters",
            "source_job_id": "Grab:1",
            "title": "Senior Data Engineer",
            "company": "Grab",
            "city": "Ho Chi Minh City",
            "country": "Vietnam",
            "is_remote": False,
            "role_category": "data",
            "seniority_level": "senior",
            "url": "https://jobs.smartrecruiters.com/Grab/1",
            "content_hash": "hash-1",
            "skills": ["Python", "SQL", "dbt", "Kubernetes", "Apache Airflow"],
            "snippet": "Build streaming and batch pipelines.",
        },
        {
            "job_key": "job-2",
            "source": "jobicy",
            "source_job_id": "99",
            "title": "Analytics Engineer",
            "company": "RemoteDataCo",
            "city": "Remote (Vietnam)",
            "country": "Vietnam",
            "is_remote": True,
            "role_category": "data",
            "seniority_level": "middle",
            "url": "https://jobicy.com/jobs/99",
            "content_hash": "hash-2",
            "skills": ["Python", "SQL", "dbt", "PostgreSQL"],
            "snippet": "Transform data warehouse models using dbt.",
        },
    ]


def test_incremental_indexing_skips_unchanged_jobs() -> None:
    llm = FakeLLMClient()
    store = InMemoryVectorStore()
    jobs = _sample_jobs()

    first = index_jobs_to_qdrant(jobs, llm, store)
    assert first.embedded_count == 2
    assert first.skipped_unchanged_count == 0
    assert first.collection_total_vectors == 2
    assert llm.embed_doc_calls == 1

    # Second run with identical hashes must make 0 embedding calls
    second = index_jobs_to_qdrant(jobs, llm, store)
    assert second.embedded_count == 0
    assert second.skipped_unchanged_count == 2
    assert llm.embed_doc_calls == 1


def test_skill_gap_advisor_computes_grounded_missing_skills_and_citations() -> None:
    llm = FakeLLMClient()
    store = InMemoryVectorStore()
    index_jobs_to_qdrant(_sample_jobs(), llm, store)

    extractor = SkillExtractor(load_yaml_config("skills.yaml"))
    advisor = SkillGapAdvisor(skill_extractor=extractor, llm_client=llm, vector_store=store)

    result = advisor.analyze(
        SkillGapRequest(
            cv_text="Data Engineer skilled in Python, SQL, Postgres, and Airflow.",
            target_role="data",
            top_k=5,
        )
    )

    assert "Python" in result.cv_skills
    assert "PostgreSQL" in result.cv_skills
    assert "Apache Airflow" in result.cv_skills
    assert result.retrieved_count == 2
    assert result.missing_skills[0].skill_name == "dbt"
    assert result.missing_skills[0].demand_count == 2
    assert result.missing_skills[0].supporting_job_indices == [1, 2]
    assert "[1]" in llm.last_prompt
    assert "[2]" in llm.last_prompt
    assert len(result.citations) == 2
    assert result.citations[0].url.startswith("https://")


def test_rag_skill_gap_api_endpoint_offline() -> None:
    llm = FakeLLMClient()
    store = InMemoryVectorStore()
    index_jobs_to_qdrant(_sample_jobs(), llm, store)
    advisor = SkillGapAdvisor(
        skill_extractor=SkillExtractor(load_yaml_config("skills.yaml")),
        llm_client=llm,
        vector_store=store,
    )

    app.dependency_overrides[get_rag_advisor] = lambda: advisor
    try:
        client = TestClient(app)
        resp = client.post(
            "/rag/skill-gap",
            json={"cv_text": "Python, SQL, Docker, FastAPI", "target_role": "data", "top_k": 5},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["model_used"] == "gemini-3.5-flash-lite"
        assert any(m["skill_name"] == "dbt" for m in body["missing_skills"])
        assert len(body["citations"]) == 2
    finally:
        app.dependency_overrides.pop(get_rag_advisor, None)


def test_real_qdrant_in_memory_search_and_payload_filters() -> None:
    store = QdrantJobStore(url=":memory:", collection_name="test_mem")
    store.ensure_collection()

    v1 = [1.0] + [0.0] * (EMBEDDING_DIM - 1)
    v2 = [0.0, 1.0] + [0.0] * (EMBEDDING_DIM - 2)
    jobs = _sample_jobs()
    store.upsert_points(
        point_ids=["00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000002"],
        vectors=[v1, v2],
        payloads=jobs,
    )
    assert store.count_vectors() == 2

    hits_remote = store.search(query_vector=v1, limit=5, is_remote=True)
    assert len(hits_remote) == 1
    assert hits_remote[0][1]["job_key"] == "job-2"

    hits_all = store.search(query_vector=v1, limit=5)
    assert hits_all[0][1]["job_key"] == "job-1"


def test_parse_gemini_retry_delay_from_429_message() -> None:
    msg = "429 RESOURCE_EXHAUSTED. Please retry in 14.03265181s."
    assert parse_retry_delay_seconds(msg) == 14.03265181
    assert parse_retry_delay_seconds("Generic 500 error") is None
