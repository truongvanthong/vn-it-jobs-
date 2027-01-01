import json
from pathlib import Path

import httpx

from src.config import load_yaml_config
from src.db.enricher import _extract_fragments_and_salary
from src.ingestion.base import compute_content_hash
from src.ingestion.greenhouse import GreenhouseAdapter
from src.ingestion.http_client import PoliteHttpClient
from src.ingestion.it_filter import ITJobFilter
from src.parsing.skills import SkillExtractor

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def test_greenhouse_adapter_filters_vn_and_it_and_scrubs_pii_offline() -> None:
    fixture = json.loads((FIXTURES_DIR / "greenhouse_sample.json").read_text(encoding="utf-8"))

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/boards/samplegh/jobs"):
            assert request.url.params.get("content") == "true"
            return httpx.Response(200, json=fixture)
        return httpx.Response(404, json={"error": "Not found"})

    client = PoliteHttpClient(
        user_agent="VN-IT-Job-Market-Test/0.1",
        rate_limit_rps=0,
        max_retries=1,
        transport=httpx.MockTransport(handler),
    )
    adapter = GreenhouseAdapter(
        source_config={
            "base_url": "https://boards-api.greenhouse.io/v1",
            "boards": [{"token": "samplegh", "display_name": "SampleGreenhouseVN"}],
            "location_keywords": ["vietnam", "ho chi minh", "hanoi"],
        },
        it_filter=ITJobFilter(load_yaml_config("it_filter.yaml")),
        user_agent="VN-IT-Job-Market-Test/0.1",
        http_client=client,
    )

    with client:
        records = adapter.fetch_jobs()

    # Keeps 9001001 (VN + IT), drops 9001002 (VN + non-IT Finance), drops 9001003 (US-only).
    assert len(records) == 1
    rec = records[0]
    assert rec.source == "greenhouse"
    assert rec.source_job_id == "samplegh:9001001"
    assert rec.url == "https://job-boards.greenhouse.io/samplegh/jobs/9001001"
    assert rec.content_hash == compute_content_hash(rec.payload)

    content = rec.payload["content"]
    assert "recruiter@samplegh.vn" not in content
    assert "0912 345 678" not in content
    assert "[REDACTED_EMAIL]" in content
    assert "[REDACTED_PHONE]" in content

    # Verify HTML-escaped Greenhouse content yields canonical skills cleanly.
    fragments, salary = _extract_fragments_and_salary("greenhouse", rec.payload)
    assert salary.salary_min_orig is None
    extractor = SkillExtractor(load_yaml_config("skills.yaml"))
    skills = extractor.extract(*fragments)
    assert {"Python", "Apache Spark", "dbt", "PostgreSQL", "Kubernetes"}.issubset(set(skills))
