import contextlib
import uuid
from typing import Any, Protocol

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from src.rag.gemini_client import EMBEDDING_DIM

POINT_UUID_NAMESPACE = uuid.UUID("7f3b5c4e-9d1a-4b2c-8e6f-1a2b3c4d5e6f")


def job_key_to_point_id(job_key: str) -> str:
    """Deterministic UUIDv5 point ID derived from fact_job_posting.job_key."""
    return str(uuid.uuid5(POINT_UUID_NAMESPACE, job_key))


class VectorStoreProtocol(Protocol):
    collection_name: str

    def ensure_collection(self) -> None: ...

    def get_existing_hashes(self, point_ids: list[str]) -> dict[str, str]: ...

    def upsert_points(
        self, point_ids: list[str], vectors: list[list[float]], payloads: list[dict[str, Any]]
    ) -> None: ...

    def search(
        self,
        query_vector: list[float],
        limit: int = 8,
        role_category: str | None = None,
        city: str | None = None,
        is_remote: bool | None = None,
    ) -> list[tuple[float, dict[str, Any]]]: ...

    def count_vectors(self) -> int: ...


class QdrantJobStore:
    """Qdrant vector store wrapper supporting both local Docker Qdrant and Qdrant Cloud Free."""

    def __init__(
        self,
        url: str,
        api_key: str | None = None,
        collection_name: str = "vn_it_jobs",
        timeout: float = 20.0,
    ) -> None:
        self.collection_name = collection_name
        clean_key = api_key.strip() if api_key and api_key.strip() else None
        self._client = QdrantClient(url=url.strip(), api_key=clean_key, timeout=timeout)

    def ensure_collection(self) -> None:
        if not self._client.collection_exists(self.collection_name):
            self._client.create_collection(
                collection_name=self.collection_name,
                vectors_config=qmodels.VectorParams(
                    size=EMBEDDING_DIM,
                    distance=qmodels.Distance.COSINE,
                ),
            )

        # Ensure payload filter indexes exist (required on Qdrant Cloud for filtered queries)
        for field_name, field_type in (
            ("role_category", qmodels.PayloadSchemaType.KEYWORD),
            ("city", qmodels.PayloadSchemaType.KEYWORD),
            ("is_remote", qmodels.PayloadSchemaType.BOOL),
        ):
            with contextlib.suppress(Exception):
                self._client.create_payload_index(
                    collection_name=self.collection_name,
                    field_name=field_name,
                    field_schema=field_type,
                )

    def get_existing_hashes(self, point_ids: list[str]) -> dict[str, str]:
        if not point_ids or not self._client.collection_exists(self.collection_name):
            return {}
        existing: dict[str, str] = {}
        chunk_size = 100
        for i in range(0, len(point_ids), chunk_size):
            batch_ids = point_ids[i : i + chunk_size]
            records = self._client.retrieve(
                collection_name=self.collection_name,
                ids=batch_ids,
                with_payload=["content_hash"],
                with_vectors=False,
            )
            for rec in records:
                payload = rec.payload or {}
                if "content_hash" in payload:
                    existing[str(rec.id)] = str(payload["content_hash"])
        return existing

    def upsert_points(
        self,
        point_ids: list[str],
        vectors: list[list[float]],
        payloads: list[dict[str, Any]],
    ) -> None:
        points = [
            qmodels.PointStruct(id=pid, vector=vec, payload=payload)
            for pid, vec, payload in zip(point_ids, vectors, payloads, strict=True)
        ]
        chunk_size = 64
        for i in range(0, len(points), chunk_size):
            self._client.upsert(
                collection_name=self.collection_name,
                points=points[i : i + chunk_size],
                wait=True,
            )

    def search(
        self,
        query_vector: list[float],
        limit: int = 8,
        role_category: str | None = None,
        city: str | None = None,
        is_remote: bool | None = None,
    ) -> list[tuple[float, dict[str, Any]]]:
        conditions: list[qmodels.FieldCondition] = []
        if role_category:
            conditions.append(
                qmodels.FieldCondition(
                    key="role_category", match=qmodels.MatchValue(value=role_category)
                )
            )
        if city:
            conditions.append(
                qmodels.FieldCondition(key="city", match=qmodels.MatchValue(value=city))
            )
        if is_remote is not None:
            conditions.append(
                qmodels.FieldCondition(key="is_remote", match=qmodels.MatchValue(value=is_remote))
            )

        query_filter = qmodels.Filter(must=conditions) if conditions else None
        result = self._client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=query_filter,
            limit=limit,
            with_payload=True,
        )
        return [(float(pt.score), dict(pt.payload or {})) for pt in result.points]

    def count_vectors(self) -> int:
        if not self._client.collection_exists(self.collection_name):
            return 0
        resp = self._client.count(collection_name=self.collection_name, exact=True)
        return int(resp.count)
