import logging
import time
from typing import Protocol

from google import genai
from google.genai import types
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 768


def _is_retryable_gemini_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(tok in msg for tok in ("429", "resource_exhausted", "503", "500", "timeout"))


class LLMClientProtocol(Protocol):
    embedding_model: str
    generation_model: str

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...

    def generate_skill_gap_advice(self, prompt: str) -> str: ...


class GeminiRagClient:
    """Wrapper around official google-genai SDK tuned for Gemini API Free Tier."""

    def __init__(
        self,
        api_key: str,
        embedding_model: str = "gemini-embedding-001",
        generation_model: str = "gemini-2.5-flash",
        batch_size: int = 32,
        batch_delay_seconds: float = 1.0,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("GEMINI_API_KEY is required for RAG operations")
        self.embedding_model = embedding_model
        self.generation_model = generation_model
        self._batch_size = max(1, batch_size)
        self._batch_delay_seconds = max(0.0, batch_delay_seconds)
        self._client = genai.Client(api_key=api_key.strip())

    @retry(
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=2, min=2, max=30),
        retry=retry_if_exception(_is_retryable_gemini_error),
        reraise=True,
    )
    def _embed_batch(self, texts: list[str], task_type: str) -> list[list[float]]:
        response = self._client.models.embed_content(
            model=self.embedding_model,
            contents=texts,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=EMBEDDING_DIM,
            ),
        )
        embeddings = getattr(response, "embeddings", None)
        if not embeddings:
            raise RuntimeError("Gemini embed_content returned empty embeddings")
        return [list(emb.values) for emb in embeddings]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for idx in range(0, len(texts), self._batch_size):
            batch = texts[idx : idx + self._batch_size]
            if idx > 0 and self._batch_delay_seconds > 0:
                time.sleep(self._batch_delay_seconds)
            vectors.extend(self._embed_batch(batch, task_type="RETRIEVAL_DOCUMENT"))
        return vectors

    def embed_query(self, text: str) -> list[float]:
        vectors = self._embed_batch([text], task_type="RETRIEVAL_QUERY")
        return vectors[0]

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=20),
        retry=retry_if_exception(_is_retryable_gemini_error),
        reraise=True,
    )
    def generate_skill_gap_advice(self, prompt: str) -> str:
        response = self._client.models.generate_content(
            model=self.generation_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.2,
                max_output_tokens=1200,
                system_instruction=(
                    "Bạn là Senior Data & Software Engineering Career Advisor tại Việt Nam. "
                    "Chỉ dùng thông tin từ danh sách tin tuyển dụng được cung cấp ([1]..[N]). "
                    "Tuyệt đối không bịa thêm tên công ty, mức lương hay yêu cầu ngoài tài liệu. "
                    "Luôn trích dẫn [1], [2]... ngay sau mỗi kỹ năng còn thiếu, viết tiếng Việt."
                ),
            ),
        )
        return (response.text or "").strip()
