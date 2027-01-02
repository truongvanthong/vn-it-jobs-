import ipaddress
import logging
import math
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

import psycopg
from fastapi import HTTPException, Request

from src.config import Settings

logger = logging.getLogger("uvicorn.error")


def _parse_valid_ip(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip().strip("[]")
    if not cleaned:
        return None
    try:
        return str(ipaddress.ip_address(cleaned))
    except ValueError:
        return None


def extract_client_ip(
    request: Request,
    *,
    strategy: str = "direct",
    trusted_header: str = "true-client-ip",
    trusted_proxy_hops: int = 2,
) -> str:
    """Resolve real client IP safely without trusting client-injected leftmost X-Forwarded-For.

    Strategies:
    - 'direct': ignore all forwarding headers; use direct peer request.client.host.
    - 'header': trust ONLY a single proxy-overwritten header (e.g. True-Client-IP or
      CF-Connecting-IP set by Render/Cloudflare), falling back to request.client.host.
    - 'xff_rightmost': take the Nth IP from the RIGHT of X-Forwarded-For (where N =
      trusted_proxy_hops), so attacker-prepended entries on the left are ignored.
    """
    remote_ip = _parse_valid_ip(request.client.host if request.client else None) or (
        request.client.host if request.client and request.client.host else "unknown"
    )

    if strategy == "header":
        header_ip = _parse_valid_ip(request.headers.get(trusted_header))
        if header_ip:
            return header_ip
        return remote_ip

    if strategy == "xff_rightmost":
        raw_xff = request.headers.get("x-forwarded-for") or ""
        hops = [ip for part in raw_xff.split(",") if (ip := _parse_valid_ip(part))]
        if trusted_proxy_hops >= 1 and len(hops) >= trusted_proxy_hops:
            return hops[-trusted_proxy_hops]
        return remote_ip

    # 'direct' (or any unknown value): never trust client-supplied forwarding headers
    return remote_ip


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client identity."""

    def __init__(
        self,
        max_requests: int,
        window_seconds: int,
        time_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_requests < 1:
            raise ValueError("max_requests must be >= 1")
        if window_seconds < 1:
            raise ValueError("window_seconds must be >= 1")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._time_fn = time_fn
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds) and record the request if allowed."""
        now = self._time_fn()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, math.ceil(self.window_seconds - (now - bucket[0])))
                return False, retry_after
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


class DailyQuotaLimiter(Protocol):
    def consume(self) -> tuple[bool, int]: ...


def _seconds_until_next_day(now_local: datetime) -> int:
    next_midnight = (now_local + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return max(1, math.ceil((next_midnight - now_local).total_seconds()))


class InMemoryDailyQuotaLimiter:
    """Global daily request quota independent of client IP (thread-safe)."""

    def __init__(
        self,
        daily_limit: int,
        tz_name: str = "Asia/Ho_Chi_Minh",
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        if daily_limit < 1:
            raise ValueError("daily_limit must be >= 1")
        self.daily_limit = daily_limit
        self._tz = ZoneInfo(tz_name)
        self._now_fn = now_fn or (lambda: datetime.now(UTC))
        self._lock = threading.Lock()
        self._counts: dict[date, int] = {}

    def consume(self) -> tuple[bool, int]:
        now_local = self._now_fn().astimezone(self._tz)
        today = now_local.date()
        with self._lock:
            # Prune previous dates to keep memory bounded
            if self._counts and today not in self._counts:
                self._counts.clear()
            used = self._counts.get(today, 0)
            if used >= self.daily_limit:
                return False, _seconds_until_next_day(now_local)
            self._counts[today] = used + 1
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._counts.clear()


class PostgresDailyQuotaLimiter:
    """PostgreSQL-backed global daily quota surviving stateless container restarts."""

    def __init__(
        self,
        settings: Settings,
        daily_limit: int,
        fallback: InMemoryDailyQuotaLimiter | None = None,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        if daily_limit < 1:
            raise ValueError("daily_limit must be >= 1")
        self._settings = settings
        self.daily_limit = daily_limit
        self._tz = ZoneInfo(settings.tz)
        self._now_fn = now_fn or (lambda: datetime.now(UTC))
        self._fallback = fallback or InMemoryDailyQuotaLimiter(
            daily_limit=daily_limit, tz_name=settings.tz, now_fn=self._now_fn
        )
        self._table_ensured = False
        self._init_lock = threading.Lock()

    def _ensure_table(self) -> None:
        if self._table_ensured:
            return
        with self._init_lock:
            if self._table_ensured:
                return
            with psycopg.connect(self._settings.postgres_dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute("CREATE SCHEMA IF NOT EXISTS ops")
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS ops.rag_daily_usage (
                            usage_date DATE PRIMARY KEY,
                            request_count INTEGER NOT NULL DEFAULT 0 CHECK (request_count >= 0),
                            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
                        )
                        """
                    )
                conn.commit()
            self._table_ensured = True

    def consume(self) -> tuple[bool, int]:
        now_local = self._now_fn().astimezone(self._tz)
        today = now_local.date()
        try:
            self._ensure_table()
            with psycopg.connect(self._settings.postgres_dsn, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO ops.rag_daily_usage (usage_date, request_count, updated_at)
                        VALUES (%s, 1, now())
                        ON CONFLICT (usage_date)
                        DO UPDATE SET
                            request_count = ops.rag_daily_usage.request_count + 1,
                            updated_at = now()
                        WHERE ops.rag_daily_usage.request_count < %s
                        RETURNING request_count
                        """,
                        (today, self.daily_limit),
                    )
                    row = cur.fetchone()
                conn.commit()
            if row is not None:
                return True, 0
            return False, _seconds_until_next_day(now_local)
        except Exception:
            logger.warning(
                "Postgres daily quota unavailable; falling back to in-memory daily limiter",
                exc_info=True,
            )
            return self._fallback.consume()


def enforce_rate_limit(
    request: Request,
    limiter: SlidingWindowRateLimiter,
    scope: str,
    settings: Settings,
) -> None:
    strategy = settings.effective_client_ip_strategy
    client_ip = extract_client_ip(
        request,
        strategy=strategy,
        trusted_header=settings.trusted_client_ip_header,
        trusted_proxy_hops=settings.trusted_proxy_hops,
    )
    logger.info(
        "rag_rate_limit scope=%s strategy=%s resolved_ip=%s remote=%s "
        "true_client_ip=%s cf_connecting_ip=%s xff=%s",
        scope,
        strategy,
        client_ip,
        request.client.host if request.client else None,
        request.headers.get("true-client-ip"),
        request.headers.get("cf-connecting-ip"),
        request.headers.get("x-forwarded-for"),
    )
    allowed, retry_after = limiter.check(f"{scope}:{client_ip}")
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests to RAG endpoint. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )


def enforce_daily_quota(quota_limiter: DailyQuotaLimiter) -> None:
    allowed, retry_after = quota_limiter.consume()
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Daily AI analysis quota reached. Please try again tomorrow.",
            headers={"Retry-After": str(retry_after)},
        )
