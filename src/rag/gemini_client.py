import logging
import re
import time
from typing import Protocol

from google import genai
from google.genai import types
from tenacity import RetryCallState, Retrying, retry_if_exception, stop_after_attempt

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 768
RETRY_IN_PATTERN = re.compile(r"retry\s+in\s+(\d+(?:\.\d+)?)s", flags=re.IGNORECASE)
SYSTEM_INSTRUCTION = (
    "Bạn là Senior Data & Software Engineering Career Advisor tại Việt Nam. "
    "Chỉ dùng thông tin từ danh sách tin tuyển dụng được cung cấp ([1]..[N]). "
    "Tuyệt đối không bịa thêm tên công ty, mức lương hay yêu cầu ngoài tài liệu. "
    "Luôn trích dẫn [1], [2]... ngay sau mỗi kỹ năng còn thiếu, viết tiếng Việt."
)


def _is_retryable_gemini_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return any(tok in msg for tok in ("429", "resource_exhausted", "503", "500", "timeout"))


def parse_retry_delay_seconds(error_text: str) -> float | None:
    """Extract server-advised retry delay (e.g. 'Please retry in 14.03s') if present."""
    match = RETRY_IN_PATTERN.search(error_text)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def _compute_gemini_wait(retry_state: RetryCallState) -> float:
    exc = retry_state.outcome.exception() if retry_state.outcome else None
    if exc is not None:
        advised = parse_retry_delay_seconds(str(exc))
        if advised is not None:
            wait_s = min(max(advised + 2.0, 5.0), 75.0)
            logger.warning("Gemini 429/transient error; waiting %.1fs as advised", wait_s)
            return wait_s
        if "429" in str(exc) or "resource_exhausted" in str(exc).lower():
            wait_s = min(20.0 * retry_state.attempt_number, 65.0)
            logger.warning("Gemini 429 quota hit; waiting %.1fs", wait_s)
            return wait_s
    return min(2.0 ** retry_state.attempt_number, 30.0)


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
        generation_model: str = "gemini-3.5-flash-lite",
        batch_size: int = 45,
        batch_delay_seconds: float = 1.5,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("GEMINI_API_KEY is required for RAG operations")
        self.embedding_model = embedding_model
        self.generation_model = generation_model
        self._batch_size = max(1, batch_size)
        self._batch_delay_seconds = max(0.0, batch_delay_seconds)
        self._client = genai.Client(api_key=api_key.strip())

    def _embed_batch(self, texts: list[str], task_type: str) -> list[list[float]]:
        retrying = Retrying(
            stop=stop_after_attempt(6),
            wait=_compute_gemini_wait,
            retry=retry_if_exception(_is_retryable_gemini_error),
            reraise=True,
        )
        for attempt in retrying:
            with attempt:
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
        raise RuntimeError("Exhausted Gemini embedding retries")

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

    def generate_skill_gap_advice(self, prompt: str) -> str:
        retrying = Retrying(
            stop=stop_after_attempt(4),
            wait=_compute_gemini_wait,
            retry=retry_if_exception(_is_retryable_gemini_error),
            reraise=True,
        )
        for attempt in retrying:
            with attempt:
                response = self._client.models.generate_content(
                    model=self.generation_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.2,
                        max_output_tokens=1200,
                        system_instruction=SYSTEM_INSTRUCTION,
                    ),
                )
                return (response.text or "").strip()
        raise RuntimeError("Exhausted Gemini generation retries")
