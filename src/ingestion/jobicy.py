import logging
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from src.ingestion.base import BaseJobSourceAdapter, RawJobRecord, compute_content_hash
from src.ingestion.http_client import PoliteHttpClient
from src.ingestion.it_filter import ITJobFilter
from src.ingestion.pii import scrub_pii

logger = logging.getLogger(__name__)


class JobicyAdapter(BaseJobSourceAdapter):
    """Adapter for Jobicy official Public Jobs API (remote jobs eligible for Vietnam/APAC)."""

    def __init__(
        self,
        source_config: dict[str, Any],
        it_filter: ITJobFilter,
        user_agent: str,
        tz_name: str = "Asia/Ho_Chi_Minh",
        http_client: PoliteHttpClient | None = None,
    ) -> None:
        self._base_url: str = source_config["base_url"]
        self._geos: list[str] = list(source_config.get("geos", ["vietnam"]))
        self._count: int = int(source_config.get("count", 50))
        self._allowed_geo_keywords: tuple[str, ...] = tuple(
            k.strip().lower()
            for k in source_config.get(
                "allowed_geo_keywords", ["vietnam", "apac", "asia", "anywhere", "worldwide"]
            )
            if k.strip()
        )
        self._rate_limit_rps: float = float(source_config.get("rate_limit_rps", 1.0))
        self._max_retries: int = int(source_config.get("max_retries", 3))
        self._connect_timeout: float = float(source_config.get("connect_timeout_seconds", 5.0))
        self._read_timeout: float = float(source_config.get("read_timeout_seconds", 15.0))
        self._it_filter = it_filter
        self._user_agent = user_agent
        self._tz = ZoneInfo(tz_name)
        self._external_client = http_client

    @property
    def source_name(self) -> str:
        return "jobicy"

    def _build_client(self) -> PoliteHttpClient:
        return PoliteHttpClient(
            user_agent=self._user_agent,
            rate_limit_rps=self._rate_limit_rps,
            max_retries=self._max_retries,
            connect_timeout=self._connect_timeout,
            read_timeout=self._read_timeout,
        )

    def _is_vn_eligible_geo(self, job_geo: str | None) -> bool:
        geo = (job_geo or "").strip().lower()
        if not geo:
            return True
        return any(kw in geo for kw in self._allowed_geo_keywords)

    def _collect_with_client(self, client: PoliteHttpClient) -> list[RawJobRecord]:
        records_by_id: dict[str, RawJobRecord] = {}

        for geo in self._geos:
            try:
                data = client.get_json(self._base_url, params={"count": self._count, "geo": geo})
            except httpx.HTTPError as exc:
                logger.warning("Failed fetching Jobicy geo=%s: %s", geo, exc)
                continue

            jobs = data.get("jobs", []) if isinstance(data, dict) else []
            kept = 0
            for item in jobs:
                job_id = str(item.get("id", "")).strip()
                if not job_id or job_id in records_by_id:
                    continue

                if not self._is_vn_eligible_geo(item.get("jobGeo")):
                    continue

                industries = item.get("jobIndustry") or []
                industry_label = (
                    ", ".join(str(x) for x in industries)
                    if isinstance(industries, list)
                    else str(industries)
                )
                if not self._it_filter.is_it_job(
                    title=str(item.get("jobTitle") or ""),
                    function_label=industry_label,
                ):
                    continue

                scrubbed = scrub_pii(item)
                scraped_at = datetime.now(UTC)
                scraped_date = scraped_at.astimezone(self._tz).date()
                job_url = str(scrubbed.get("url") or f"https://jobicy.com/jobs/{job_id}")

                records_by_id[job_id] = RawJobRecord(
                    source=self.source_name,
                    source_job_id=job_id,
                    url=job_url,
                    scraped_at=scraped_at,
                    scraped_date=scraped_date,
                    content_hash=compute_content_hash(scrubbed),
                    payload=scrubbed,
                )
                kept += 1

            logger.info("Jobicy [geo=%s]: total=%d, kept_vn_it=%d", geo, len(jobs), kept)

        return list(records_by_id.values())

    def fetch_jobs(self) -> list[RawJobRecord]:
        if self._external_client is not None:
            return self._collect_with_client(self._external_client)
        with self._build_client() as client:
            return self._collect_with_client(client)
