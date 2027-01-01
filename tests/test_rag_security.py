from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api import main as api_main
from src.api.rate_limit import SlidingWindowRateLimiter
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


def test_rag_endpoints_enforce_rate_limits_with_429_and_retry_after() -> None:
    tight_llm = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    tight_light = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)

    api_main.app.dependency_overrides[api_main.get_rag_advisor] = lambda: _DummyAdvisor()
    api_main.app.dependency_overrides[api_main.get_settings] = lambda: Settings(
        GEMINI_API_KEY="fake", QDRANT_URL=""
    )

    try:
        with (
            patch.object(api_main, "rag_llm_rate_limiter", tight_llm),
            patch.object(api_main, "rag_light_rate_limiter", tight_light),
        ):
            client = TestClient(api_main.app)
            headers_a = {"X-Forwarded-For": "203.0.113.10"}
            headers_b = {"X-Forwarded-For": "203.0.113.20"}

            # 1) /rag/status & /rag/parse-cv share rag_light bucket (max=2)
            assert client.get("/rag/status", headers=headers_a).status_code == 200
            assert (
                client.post(
                    "/rag/parse-cv",
                    headers=headers_a,
                    files={"file": ("cv.txt", b"Python PostgreSQL Docker", "text/plain")},
                ).status_code
                == 200
            )
            blocked_light = client.get("/rag/status", headers=headers_a)
            assert blocked_light.status_code == 429
            assert int(blocked_light.headers["Retry-After"]) >= 1
            # Different client IP still passes
            assert client.get("/rag/status", headers=headers_b).status_code == 200

            # 2) /rag/skill-gap & /rag/skill-gap-file share rag_llm bucket (max=2)
            assert (
                client.post(
                    "/rag/skill-gap",
                    headers=headers_a,
                    json={"cv_text": "Python SQL Docker Kubernetes", "top_k": 3},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/rag/skill-gap-file",
                    headers=headers_a,
                    files={"file": ("cv.txt", b"Python SQL Docker", "text/plain")},
                ).status_code
                == 200
            )
            blocked_llm = client.post(
                "/rag/skill-gap",
                headers=headers_a,
                json={"cv_text": "Python SQL Docker Kubernetes", "top_k": 3},
            )
            assert blocked_llm.status_code == 429
            assert int(blocked_llm.headers["Retry-After"]) >= 1
            # Different client IP still passes
            assert (
                client.post(
                    "/rag/skill-gap",
                    headers=headers_b,
                    json={"cv_text": "Python SQL Docker Kubernetes", "top_k": 3},
                ).status_code
                == 200
            )
    finally:
        api_main.app.dependency_overrides.clear()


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

            # /rag/status must not expose raw exception text
            status_resp = client.get("/rag/status")
            assert status_resp.status_code == 200
            status_body = status_resp.json()
            assert status_body["qdrant_reachable"] is False
            assert status_body["detail"] == "Vector store unavailable."
            assert secret_marker not in status_resp.text
            assert host_marker not in status_resp.text

            # /rag/skill-gap must return generic 502 without leaking exception text
            gap_resp = client.post(
                "/rag/skill-gap",
                json={"cv_text": "Python SQL Docker Kubernetes", "top_k": 3},
            )
            assert gap_resp.status_code == 502
            assert secret_marker not in gap_resp.text
            assert host_marker not in gap_resp.text
            assert "RuntimeError" not in gap_resp.text

            # /rag/skill-gap-file must also return generic 502 without leaking exception text
            gap_file_resp = client.post(
                "/rag/skill-gap-file",
                files={"file": ("cv.txt", b"Python SQL Docker", "text/plain")},
            )
            assert gap_file_resp.status_code == 502
            assert secret_marker not in gap_file_resp.text
            assert host_marker not in gap_file_resp.text

            # Unexpected internal crash in /rag/parse-cv must return generic 500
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
