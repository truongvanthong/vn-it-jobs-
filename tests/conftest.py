from collections.abc import Iterator
from unittest.mock import patch

import pytest

from src.api import main as api_main
from src.api.rate_limit import InMemoryDailyQuotaLimiter


@pytest.fixture(autouse=True)
def _isolate_rate_limiters() -> Iterator[None]:
    """Keep offline unit tests fast and isolated from Postgres or prior test buckets."""
    api_main.rag_llm_rate_limiter.reset()
    api_main.rag_light_rate_limiter.reset()
    in_memory_daily = InMemoryDailyQuotaLimiter(daily_limit=1000)
    with patch.object(api_main, "rag_llm_daily_quota", in_memory_daily):
        yield
    api_main.rag_llm_rate_limiter.reset()
    api_main.rag_light_rate_limiter.reset()
