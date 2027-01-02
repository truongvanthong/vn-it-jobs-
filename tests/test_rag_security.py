from datetime import UTC, datetime
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api import main as api_main
from src.api.rate_limit import (
    InMemoryDailyQuotaLimiter,
    PostgresDailyQuotaLimiter,
    SlidingWindowRateLimiter,
)
from src.config import Settings
from src.rag.schemas import SkillGapRequest, SkillGapResponse


class _DummyAdvisor:
    def __init__(self, should_fail: bool = False) -> None:
        self._should_fail = should_fail

    def analyze(self, request: SkillGapRequest) -> SkillGapResponse:
        if self._should_fail:
            raise RuntimeError("INTERNAL_SECRET_KEY=AIzaSyLEAKED123 host=secret-db.internal")
        return SkillGapResponse(
            cv_skills=["Python"],
            matched_skills=["Python"],
            missing_skills=[],
            retrieved_count=0,
            advice_markdown="OK",
            citations=[],
            model_used="gemini-3.5-flash-lite",
        )


def test_sliding_window_rate_limiter_enforces_limit_and_resets_after_window() -> None:
    now = [100.0]
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60, time_fn=lambda: now[0])

    assert limiter.check("rag_llm:1.2.3.4") == (True, 0)
    now[0] = 110.0
    assert limiter.check("rag_llm:1.2.3.4") == (True, 0)

    # 3rd request within 60s window is blocked with Retry-After = 50s (160 - 110)
    allowed, retry_after = limiter.check("rag_llm:1.2.3.4")
    assert allowed is False
    assert retry_after == 50

    # Different IP is unaffected
    assert limiter.check("rag_llm:5.6.7.8") == (True, 0)

    # Advance past 100.0 + 60.0 -> first slot expires
    now[0] = 160.1
    assert limiter.check("rag_llm:1.2.3.4") == (True, 0)


def test_spoofed_x_forwarded_for_cannot_bypass_rate_limit_in_direct_or_render_modes() -> None:
    """Prove rotating fake X-Forwarded-For values STILL hits 429 in every strategy."""
    api_main.app.dependency_overrides[api_main.get_rag_advisor] = lambda: _DummyAdvisor()

    try:
        # Case A: Direct mode (local / unproxied) ignores ALL X-Forwarded-For headers
        tight_direct = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        api_main.app.dependency_overrides[api_main.get_settings] = lambda: Settings(
            GEMINI_API_KEY="fake", QDRANT_URL="", CLIENT_IP_STRATEGY="direct"
        )
        with patch.object(api_main, "rag_light_rate_limiter", tight_direct):
            client = TestClient(api_main.app)
            assert (
                client.get("/rag/status", headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 200
            )
            assert (
                client.get("/rag/status", headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 200
            )
            blocked = client.get("/rag/status", headers={"X-Forwarded-For": "3.3.3.3"})
            assert blocked.status_code == 429
            assert int(blocked.headers["Retry-After"]) >= 1

        # Case B: Render proxy single-header mode (True-Client-IP set by proxy, XFF spoofed)
        tight_header = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        api_main.app.dependency_overrides[api_main.get_settings] = lambda: Settings(
            GEMINI_API_KEY="fake",
            QDRANT_URL="",
            CLIENT_IP_STRATEGY="header",
            TRUSTED_CLIENT_IP_HEADER="true-client-ip",
        )
        with patch.object(api_main, "rag_llm_rate_limiter", tight_header):
            client = TestClient(api_main.app)
            for idx, fake_xff in enumerate(["198.51.100.1", "198.51.100.2", "198.51.100.3"]):
                resp = client.post(
                    "/rag/skill-gap",
                    headers={
                        "X-Forwarded-For": f"{fake_xff}, 203.0.113.50, 172.70.0.1",
                        "True-Client-IP": "203.0.113.50",
                    },
                    json={"cv_text": "Python SQL Docker Kubernetes", "top_k": 3},
                )
                assert resp.status_code == (200 if idx < 2 else 429)

            # Genuine different real IP in True-Client-IP is NOT blocked
            other = client.post(
                "/rag/skill-gap",
                headers={
                    "X-Forwarded-For": "198.51.100.1, 203.0.113.99, 172.70.0.1",
                    "True-Client-IP": "203.0.113.99",
                },
                json={"cv_text": "Python SQL Docker Kubernetes", "top_k": 3},
            )
            assert other.status_code == 200

        # Case C: Rightmost XFF hop mode matching live Render 3-hop right chain
        # Observed on Render: "<spoofed>, <real_ip>, <cf_edge 172.71.x.x>, <render 10.x.x.x>"
        tight_xff = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        api_main.app.dependency_overrides[api_main.get_settings] = lambda: Settings(
            GEMINI_API_KEY="fake",
            QDRANT_URL="",
            CLIENT_IP_STRATEGY="xff_rightmost",
            TRUSTED_PROXY_HOPS=3,
        )
        with patch.object(api_main, "rag_light_rate_limiter", tight_xff):
            client = TestClient(api_main.app)
            spoof_chains = [
                "198.51.100.1, 203.0.113.77, 172.71.218.233, 10.29.146.174",
                "198.51.100.2, 198.51.100.3, 203.0.113.77, 172.71.218.100, 10.24.196.205",
                "198.51.100.4, 203.0.113.77, 172.71.218.150, 10.30.252.94",
            ]
            statuses = [
                client.get("/rag/status", headers={"X-Forwarded-For": chain}).status_code
                for chain in spoof_chains
            ]
            assert statuses == [200, 200, 429]
    finally:
        api_main.app.dependency_overrides.clear()


def test_global_daily_gemini_quota_blocks_all_ips_and_resets_next_day() -> None:
    """Global daily limit blocks /rag/skill-gap* even across completely distinct real IPs."""
    clock = [datetime(2027, 1, 2, 16, 0, 0, tzinfo=UTC)]  # 23:00 Asia/Ho_Chi_Minh
    daily_quota = InMemoryDailyQuotaLimiter(
        daily_limit=2, tz_name="Asia/Ho_Chi_Minh", now_fn=lambda: clock[0]
    )
    generous_ip = SlidingWindowRateLimiter(max_requests=100, window_seconds=60)

    api_main.app.dependency_overrides[api_main.get_rag_advisor] = lambda: _DummyAdvisor()
    api_main.app.dependency_overrides[api_main.get_settings] = lambda: Settings(
        GEMINI_API_KEY="fake",
        QDRANT_URL="",
        CLIENT_IP_STRATEGY="header",
        TRUSTED_CLIENT_IP_HEADER="true-client-ip",
    )

    try:
        with (
            patch.object(api_main, "rag_llm_rate_limiter", generous_ip),
            patch.object(api_main, "rag_llm_daily_quota", daily_quota),
        ):
            client = TestClient(api_main.app)

            # Request 1 from IP A (/rag/skill-gap) -> 200
            r1 = client.post(
                "/rag/skill-gap",
                headers={"True-Client-IP": "198.51.100.10"},
                json={"cv_text": "Python SQL Docker Kubernetes", "top_k": 3},
            )
            assert r1.status_code == 200

            # Request 2 from IP B (/rag/skill-gap-file) -> 200 (global daily limit = 2 reached)
            r2 = client.post(
                "/rag/skill-gap-file",
                headers={"True-Client-IP": "198.51.100.20"},
                files={"file": ("cv.txt", b"Python SQL Docker", "text/plain")},
            )
            assert r2.status_code == 200

            # Request 3 from brand-new IP C -> STILL 429 due to global daily quota!
            r3 = client.post(
                "/rag/skill-gap",
                headers={"True-Client-IP": "198.51.100.30"},
                json={"cv_text": "Python SQL Docker Kubernetes", "top_k": 3},
            )
            assert r3.status_code == 429
            assert "Daily AI analysis quota reached" in r3.json()["detail"]
            assert int(r3.headers["Retry-After"]) > 0

            # Non-Gemini endpoint (/rag/status) is NOT blocked by Gemini daily quota
            status_ok = client.get("/rag/status", headers={"True-Client-IP": "198.51.100.30"})
            assert status_ok.status_code == 200

            # Advance past midnight Asia/Ho_Chi_Minh (17:01 UTC = 00:01 next day VN) -> resets!
            clock[0] = datetime(2027, 1, 2, 17, 1, 0, tzinfo=UTC)
            r4 = client.post(
                "/rag/skill-gap",
                headers={"True-Client-IP": "198.51.100.30"},
                json={"cv_text": "Python SQL Docker Kubernetes", "top_k": 3},
            )
            assert r4.status_code == 200
    finally:
        api_main.app.dependency_overrides.clear()


def test_postgres_daily_quota_atomic_sql_and_fallback() -> None:
    """Verify PostgresDailyQuotaLimiter handles DB allow, DB exhausted, and DB fallback."""
    clock = datetime(2027, 1, 2, 10, 0, 0, tzinfo=UTC)
    settings = Settings(TZ="Asia/Ho_Chi_Minh")
    limiter = PostgresDailyQuotaLimiter(settings=settings, daily_limit=2, now_fn=lambda: clock)

    class _FakeCur:
        def __init__(self, row: tuple | None) -> None:
            self._row = row

        def __enter__(self) -> "_FakeCur":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def execute(self, sql: str, params: tuple = ()) -> None:
            return None

        def fetchone(self) -> tuple | None:
            return self._row

    class _FakeConn:
        def __init__(self, row: tuple | None) -> None:
            self._row = row

        def __enter__(self) -> "_FakeConn":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def cursor(self) -> _FakeCur:
            return _FakeCur(self._row)

        def commit(self) -> None:
            return None

    with patch("src.api.rate_limit.psycopg.connect", return_value=_FakeConn((1,))):
        assert limiter.consume() == (True, 0)

    # When request_count >= limit, RETURNING returns None -> blocked with Retry-After > 0
    with patch("src.api.rate_limit.psycopg.connect", return_value=_FakeConn(None)):
        allowed, retry_after = limiter.consume()
        assert allowed is False
        assert retry_after > 0

    # When DB is down, safely falls back to in-memory limiter (limit=2 -> 3rd call blocked)
    with patch("src.api.rate_limit.psycopg.connect", side_effect=RuntimeError("db down")):
        assert limiter.consume() == (True, 0)
        assert limiter.consume() == (True, 0)
        allowed, retry_after = limiter.consume()
        assert allowed is False
        assert retry_after > 0


def test_rag_endpoints_never_leak_raw_exception_details() -> None:
    secret_marker = "AIzaSyLEAKED123"
    host_marker = "secret-db.internal"
    api_main.app.dependency_overrides[api_main.get_rag_advisor] = lambda: _DummyAdvisor(
        should_fail=True
    )
    api_main.app.dependency_overrides[api_main.get_settings] = lambda: Settings(
        GEMINI_API_KEY="fake", QDRANT_URL="http://secret-db.internal:6333"
    )

    try:
        with (
            patch.object(
                api_main,
                "rag_llm_rate_limiter",
                SlidingWindowRateLimiter(max_requests=50, window_seconds=60),
            ),
            patch.object(
                api_main,
                "rag_light_rate_limiter",
                SlidingWindowRateLimiter(max_requests=50, window_seconds=60),
            ),
            patch(
                "src.api.main.build_vector_store",
                side_effect=RuntimeError(f"Connection refused to {host_marker} {secret_marker}"),
            ),
        ):
            client = TestClient(api_main.app)

            status_resp = client.get("/rag/status")
            assert status_resp.status_code == 200
            status_body = status_resp.json()
            assert status_body["qdrant_reachable"] is False
            assert status_body["detail"] == "Vector store unavailable."
            assert secret_marker not in status_resp.text
            assert host_marker not in status_resp.text

            gap_resp = client.post(
                "/rag/skill-gap",
                json={"cv_text": "Python SQL Docker Kubernetes", "top_k": 3},
            )
            assert gap_resp.status_code == 502
            assert secret_marker not in gap_resp.text
            assert host_marker not in gap_resp.text
            assert "RuntimeError" not in gap_resp.text

            gap_file_resp = client.post(
                "/rag/skill-gap-file",
                files={"file": ("cv.txt", b"Python SQL Docker", "text/plain")},
            )
            assert gap_file_resp.status_code == 502
            assert secret_marker not in gap_file_resp.text
            assert host_marker not in gap_file_resp.text

            with patch(
                "src.api.main.parse_cv_upload",
                side_effect=RuntimeError(f"Crash {secret_marker}"),
            ):
                parse_resp = client.post(
                    "/rag/parse-cv",
                    files={"file": ("cv.txt", b"Python SQL Docker", "text/plain")},
                )
            assert parse_resp.status_code == 500
            assert secret_marker not in parse_resp.text
    finally:
        api_main.app.dependency_overrides.clear()
