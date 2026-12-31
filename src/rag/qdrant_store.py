import contextlib
import threading
import time
import uuid
from typing import Any, Protocol

from psycopg.types.json import Jsonb
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from src.config import Settings
from src.db.connection import get_connection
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


def _build_qdrant_filter(
    role_category: str | None,
    city: str | None,
    is_remote: bool | None,
) -> qmodels.Filter | None:
    conditions: list[qmodels.FieldCondition] = []
    if role_category:
        conditions.append(
            qmodels.FieldCondition(
                key="role_category", match=qmodels.MatchValue(value=role_category)
            )
        )
    if city:
        conditions.append(qmodels.FieldCondition(key="city", match=qmodels.MatchValue(value=city)))
    if is_remote is not None:
        conditions.append(
            qmodels.FieldCondition(key="is_remote", match=qmodels.MatchValue(value=is_remote))
        )
    return qmodels.Filter(must=conditions) if conditions else None


class QdrantJobStore:
    """Qdrant vector store wrapper for remote/Docker Qdrant server or pure :memory:."""

    def __init__(
        self,
        url: str,
        api_key: str | None = None,
        collection_name: str = "vn_it_jobs",
        timeout: float = 20.0,
    ) -> None:
        self.collection_name = collection_name
        clean_url = url.strip()
        if clean_url.lower() in ("memory", ":memory:"):
            self._client = QdrantClient(":memory:")
        else:
            clean_key = api_key.strip() if api_key and api_key.strip() else None
            self._client = QdrantClient(url=clean_url, api_key=clean_key, timeout=timeout)

    def ensure_collection(self) -> None:
        if not self._client.collection_exists(self.collection_name):
            self._client.create_collection(
                collection_name=self.collection_name,
                vectors_config=qmodels.VectorParams(
                    size=EMBEDDING_DIM,
                    distance=qmodels.Distance.COSINE,
                ),
            )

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
        query_filter = _build_qdrant_filter(role_category, city, is_remote)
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


class PostgresBackedQdrantStore:
    """Persists embeddings in PostgreSQL (raw.job_embeddings) and serves search via Qdrant :memory:.

    Enables 100% free, zero-credit-card Qdrant RAG on ephemeral hosts like Render Free
    without re-embedding on cold starts.
    """

    def __init__(
        self,
        settings: Settings,
        collection_name: str = "vn_it_jobs",
        embedding_model: str = "gemini-embedding-001",
        refresh_ttl_seconds: float = 120.0,
    ) -> None:
        self._settings = settings
        self.collection_name = collection_name
        self._embedding_model = embedding_model
        self._refresh_ttl = refresh_ttl_seconds
        self._lock = threading.Lock()
        self._qdrant = QdrantJobStore(url=":memory:", collection_name=collection_name)
        self._last_checked_ts: float = 0.0
        self._loaded_watermark: tuple[int, Any] | None = None

    def ensure_collection(self) -> None:
        with get_connection(self._settings) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS raw.job_embeddings (
                        job_key         TEXT PRIMARY KEY,
                        point_id        TEXT NOT NULL UNIQUE,
                        content_hash    TEXT NOT NULL,
                        embedding_model TEXT NOT NULL,
                        embedding       REAL[] NOT NULL,
                        payload         JSONB NOT NULL,
                        embedded_at     TIMESTAMPTZ NOT NULL DEFAULT now()
                    )
                    """
                )
            conn.commit()
        self._qdrant.ensure_collection()

    def _hydrate_if_needed(self) -> None:
        now = time.monotonic()
        if self._loaded_watermark is not None and (now - self._last_checked_ts) < self._refresh_ttl:
            return

        with self._lock:
            now = time.monotonic()
            if (
                self._loaded_watermark is not None
                and (now - self._last_checked_ts) < self._refresh_ttl
            ):
                return

            with get_connection(self._settings) as conn, conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM information_schema.tables
                        WHERE table_schema = 'raw' AND table_name = 'job_embeddings'
                    )
                    """
                )
                if not cur.fetchone()[0]:
                    self._last_checked_ts = now
                    return

                cur.execute("SELECT COUNT(*), MAX(embedded_at) FROM raw.job_embeddings")
                watermark = cur.fetchone()
                if watermark == self._loaded_watermark:
                    self._last_checked_ts = now
                    return

                cur.execute("SELECT point_id, embedding, payload FROM raw.job_embeddings")
                rows = cur.fetchall()

            fresh_qdrant = QdrantJobStore(url=":memory:", collection_name=self.collection_name)
            fresh_qdrant.ensure_collection()
            if rows:
                fresh_qdrant.upsert_points(
                    point_ids=[str(r[0]) for r in rows],
                    vectors=[[float(x) for x in r[1]] for r in rows],
                    payloads=[dict(r[2]) for r in rows],
                )
            self._qdrant = fresh_qdrant
            self._loaded_watermark = watermark
            self._last_checked_ts = now

    def get_existing_hashes(self, point_ids: list[str]) -> dict[str, str]:
        if not point_ids:
            return {}
        with get_connection(self._settings) as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT point_id, content_hash
                FROM raw.job_embeddings
                WHERE point_id = ANY(%s)
                  AND embedding_model = %s
                """,
                (point_ids, self._embedding_model),
            )
            return {str(r[0]): str(r[1]) for r in cur.fetchall()}

    def upsert_points(
        self,
        point_ids: list[str],
        vectors: list[list[float]],
        payloads: list[dict[str, Any]],
    ) -> None:
        self.ensure_collection()
        with get_connection(self._settings) as conn:
            with conn.cursor() as cur:
                for pid, vec, payload in zip(point_ids, vectors, payloads, strict=True):
                    cur.execute(
                        """
                        INSERT INTO raw.job_embeddings (
                            job_key,
                            point_id,
                            content_hash,
                            embedding_model,
                            embedding,
                            payload,
                            embedded_at
                        )
                        VALUES (%s, %s, %s, %s, %s::real[], %s, now())
                        ON CONFLICT (job_key)
                        DO UPDATE SET
                            point_id = EXCLUDED.point_id,
                            content_hash = EXCLUDED.content_hash,
                            embedding_model = EXCLUDED.embedding_model,
                            embedding = EXCLUDED.embedding,
                            payload = EXCLUDED.payload,
                            embedded_at = now()
                        """,
                        (
                            str(payload["job_key"]),
                            pid,
                            str(payload["content_hash"]),
                            self._embedding_model,
                            vec,
                            Jsonb(payload),
                        ),
                    )
            conn.commit()
        self._loaded_watermark = None
        self._qdrant.upsert_points(point_ids, vectors, payloads)

    def search(
        self,
        query_vector: list[float],
        limit: int = 8,
        role_category: str | None = None,
        city: str | None = None,
        is_remote: bool | None = None,
    ) -> list[tuple[float, dict[str, Any]]]:
        self._hydrate_if_needed()
        if self._qdrant.count_vectors() == 0:
            return []
        return self._qdrant.search(
            query_vector=query_vector,
            limit=limit,
            role_category=role_category,
            city=city,
            is_remote=is_remote,
        )

    def count_vectors(self) -> int:
        self._hydrate_if_needed()
        return self._qdrant.count_vectors()


_MEMORY_STORE_CACHE: dict[tuple[str, str], PostgresBackedQdrantStore] = {}


def build_vector_store(settings: Settings, timeout: float = 20.0) -> VectorStoreProtocol:
    """Create either Postgres-backed Qdrant :memory: or remote Qdrant server store."""
    clean_url = (settings.qdrant_url or "").strip()
    if clean_url.lower() in ("memory", ":memory:"):
        cache_key = (settings.postgres_dsn, settings.qdrant_collection)
        store = _MEMORY_STORE_CACHE.get(cache_key)
        if store is None:
            store = PostgresBackedQdrantStore(
                settings=settings,
                collection_name=settings.qdrant_collection,
                embedding_model=settings.gemini_embedding_model,
            )
            _MEMORY_STORE_CACHE[cache_key] = store
        return store

    return QdrantJobStore(
        url=clean_url,
        api_key=settings.qdrant_api_key,
        collection_name=settings.qdrant_collection,
        timeout=timeout,
    )
