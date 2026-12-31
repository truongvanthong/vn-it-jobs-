import json
from pathlib import Path

import httpx

from src.config import load_yaml_config
from src.ingestion.base import compute_content_hash
from src.ingestion.http_client import PoliteHttpClient
from src.ingestion.it_filter import ITJobFilter
from src.ingestion.smartrecruiters import SmartRecruitersAdapter

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _load_fixture(name: str) -> dict:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


def test_smartrecruiters_adapter_filters_it_and_scrubs_pii_offline() -> None:
    listing_fixture = _load_fixture("smartrecruiters_listing_sample.json")
    detail_1 = _load_fixture("smartrecruiters_detail_sample.json")
    detail_3 = {
        **detail_1,
        "id": "1000000003",
        "name": "Data Engineer - Marketing Analytics",
        "postingUrl": "https://jobs.smartrecruiters.com/SampleTechVN/1000000003-data-eng",
    }

    requested_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)
        if request.url.path.endswith("/companies/SampleTechVN/postings"):
            return httpx.Response(200, json=listing_fixture)
        if request.url.path.endswith("/companies/SampleTechVN/postings/1000000001"):
            return httpx.Response(200, json=detail_1)
        if request.url.path.endswith("/companies/SampleTechVN/postings/1000000003"):
            return httpx.Response(200, json=detail_3)
        return httpx.Response(404, json={"message": "Not found"})

    client = PoliteHttpClient(
        user_agent="VN-IT-Job-Market-Test/0.1",
        rate_limit_rps=0,
        max_retries=1,
        transport=httpx.MockTransport(handler),
    )

    source_cfg = {
        "base_url": "https://api.smartrecruiters.com/v1",
        "country": "vn",
        "page_size": 100,
        "companies": [{"id": "SampleTechVN", "display_name": "SampleTech Vietnam"}],
    }
    adapter = SmartRecruitersAdapter(
        source_config=source_cfg,
        it_filter=ITJobFilter(load_yaml_config("it_filter.yaml")),
        user_agent="VN-IT-Job-Market-Test/0.1",
        http_client=client,
    )

    with client:
        records = adapter.fetch_jobs()

    # Listing has 3 jobs: 2 IT (1000000001, 1000000003) and 1 non-IT Logistics Intern (1000000002).
    assert len(records) == 2
    assert all(r.source == "smartrecruiters" for r in records)
    assert [r.source_job_id for r in records] == [
        "SampleTechVN:1000000001",
        "SampleTechVN:1000000003",
    ]
    # Non-IT posting detail endpoint must NOT be called.
    assert not any("1000000002" in path for path in requested_paths)

    first = records[0]
    assert "creator" not in first.payload
    desc_text = first.payload["jobAd"]["sections"]["jobDescription"]["text"]
    assert "hr.fake@sampletech.vn" not in desc_text
    assert "0901 234 567" not in desc_text
    assert "[REDACTED_EMAIL]" in desc_text
    assert "[REDACTED_PHONE]" in desc_text
    assert first.content_hash == compute_content_hash(first.payload)


def test_content_hash_is_deterministic_regardless_of_key_order() -> None:
    payload_a = {"b": 2, "a": {"y": "hello", "x": [1, 2]}}
    payload_b = {"a": {"x": [1, 2], "y": "hello"}, "b": 2}
    assert compute_content_hash(payload_a) == compute_content_hash(payload_b)
