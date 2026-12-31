import logging
import random
import time
from typing import Any

import httpx
from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
)

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})


class RetryableHTTPError(Exception):
    """Raised on transient HTTP status codes (429 / 5xx)."""

    def __init__(self, status_code: int, url: str, retry_after: float | None = None) -> None:
        super().__init__(f"Retryable HTTP {status_code} for {url}")
        self.status_code = status_code
        self.url = url
        self.retry_after = retry_after


def _compute_wait_seconds(retry_state: RetryCallState) -> float:
    exc = retry_state.outcome.exception() if retry_state.outcome else None
    if isinstance(exc, RetryableHTTPError) and exc.retry_after is not None:
        return min(max(exc.retry_after, 0.5), 30.0)
    attempt = retry_state.attempt_number
    base_delay = min(2.0 ** (attempt - 1), 16.0)
    jitter = random.uniform(0.1, 0.6)
    return base_delay + jitter


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        return float(header_value.strip())
    except ValueError:
        return None


class PoliteHttpClient:
    """Rate-limited HTTP client with honest User-Agent, timeouts, and backoff retries."""

    def __init__(
        self,
        user_agent: str,
        rate_limit_rps: float = 1.5,
        max_retries: int = 3,
        connect_timeout: float = 5.0,
        read_timeout: float = 15.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._min_interval = 1.0 / rate_limit_rps if rate_limit_rps > 0 else 0.0
        self._max_retries = max(1, max_retries)
        self._last_request_ts: float | None = None
        self._client = httpx.Client(
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            timeout=httpx.Timeout(
                connect=connect_timeout,
                read=read_timeout,
                write=10.0,
                pool=5.0,
            ),
            follow_redirects=True,
            transport=transport,
        )

    def __enter__(self) -> "PoliteHttpClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _wait_rate_limit(self) -> None:
        if self._min_interval <= 0:
            return
        now = time.monotonic()
        if self._last_request_ts is not None:
            elapsed = now - self._last_request_ts
            remaining = self._min_interval - elapsed
            if remaining > 0:
                time.sleep(remaining)
        self._last_request_ts = time.monotonic()

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        retrying = Retrying(
            stop=stop_after_attempt(self._max_retries),
            wait=_compute_wait_seconds,
            retry=retry_if_exception_type(
                (RetryableHTTPError, httpx.TimeoutException, httpx.NetworkError)
            ),
            reraise=True,
        )
        for attempt in retrying:
            with attempt:
                self._wait_rate_limit()
                response = self._client.get(url, params=params)
                if response.status_code in RETRYABLE_STATUS_CODES:
                    retry_after = _parse_retry_after(response.headers.get("Retry-After"))
                    logger.warning(
                        "Retryable status %s from %s (attempt %s/%s)",
                        response.status_code,
                        url,
                        attempt.retry_state.attempt_number,
                        self._max_retries,
                    )
                    raise RetryableHTTPError(response.status_code, url, retry_after=retry_after)
                response.raise_for_status()
                return response.json()
        raise RuntimeError(f"Exhausted retries for {url}")
