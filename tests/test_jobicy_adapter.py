import json
from pathlib import Path

import httpx

from src.config import load_yaml_config
from src.ingestion.http_client import PoliteHttpClient
from src.ingestion.it_filter import ITJobFilter
from src.ingestion.jobicy import JobicyAdapter

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def test_jobicy_adapter_filters_geo_and_it_and_scrubs_pii_offline() -> None:
    fixture = json.loads((FIXTURES_DIR / "jobicy_sample.json").read_text(encoding="utf-8"))

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=fixture)

    client = PoliteHttpClient(
        user_agent="VN-IT-Job-Market-Test/0.1",
        rate_limit_rps=0,
        max_retries=1,
        transport=httpx.MockTransport(handler),
    )

    cfg = {
        "base_url": "https://jobicy.com/api/jobs",
        "geos": ["vietnam", "apac"],
        "count": 50,
        "allowed_geo_keywords": ["vietnam", "apac", "anywhere", "worldwide"],
    }
    adapter = JobicyAdapter(
        source_config=cfg,
        it_filter=ITJobFilter(load_yaml_config("it_filter.yaml")),
        user_agent="VN-IT-Job-Market-Test/0.1",
        http_client=client,
    )

    with client:
        records = adapter.fetch_jobs()

    # Dedupes across both geo queries; drops Thailand non-VN/non-IT rater; keeps 900001 and 900003.
    assert [r.source_job_id for r in records] == ["900001", "900003"]
    assert all(r.source == "jobicy" for r in records)
    desc = records[0].payload["jobDescription"]
    assert "hr@sampleremote.invalid" not in desc
    assert "0901234567" not in desc
    assert "[REDACTED_EMAIL]" in desc
    assert "[REDACTED_PHONE]" in desc
