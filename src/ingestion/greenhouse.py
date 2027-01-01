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


class GreenhouseAdapter(BaseJobSourceAdapter):
    """Adapter for Greenhouse official Public Job Board API (filtered to Vietnam IT jobs)."""

    def __init__(
        self,
        source_config: dict[str, Any],
        it_filter: ITJobFilter,
        user_agent: str,
        tz_name: str = "Asia/Ho_Chi_Minh",
        http_client: PoliteHttpClient | None = None,
    ) -> None:
        self._base_url: str = source_config["base_url"].rstrip("/")
        self._boards: list[dict[str, str]] = list(source_config.get("boards", []))
        self._location_keywords: tuple[str, ...] = tuple(
            k.strip().lower()
            for k in source_config.get(
                "location_keywords",
                ["vietnam", "viet nam", "ho chi minh", "hanoi", "ha noi", "da nang", "hcmc"],
            )
            if k.strip()
        )
        self._rate_limit_rps: float = float(source_config.get("rate_limit_rps", 1.5))
        self._max_retries: int = int(source_config.get("max_retries", 3))
        self._connect_timeout: float = float(source_config.get("connect_timeout_seconds", 5.0))
        self._read_timeout: float = float(source_config.get("read_timeout_seconds", 15.0))
        self._it_filter = it_filter
        self._user_agent = user_agent
        self._tz = ZoneInfo(tz_name)
        self._external_client = http_client

    @property
    def source_name(self) -> str:
        return "greenhouse"

    def _build_client(self) -> PoliteHttpClient:
        return PoliteHttpClient(
            user_agent=self._user_agent,
            rate_limit_rps=self._rate_limit_rps,
            max_retries=self._max_retries,
            connect_timeout=self._connect_timeout,
            read_timeout=self._read_timeout,
        )

    def _is_vietnam_location(self, item: dict[str, Any]) -> bool:
        candidates: list[str] = []
        loc = item.get("location")
        if isinstance(loc, dict) and loc.get("name"):
            candidates.append(str(loc["name"]))

        for office in item.get("offices") or []:
            if isinstance(office, dict):
                if office.get("location"):
                    candidates.append(str(office["location"]))
                if office.get("name"):
                    candidates.append(str(office["name"]))

        combined = " | ".join(candidates).lower()
        return any(kw in combined for kw in self._location_keywords)

    @staticmethod
    def _extract_function_label(item: dict[str, Any]) -> str | None:
        labels: list[str] = []
        for dept in item.get("departments") or []:
            if isinstance(dept, dict) and dept.get("name"):
                labels.append(str(dept["name"]))

        for meta in item.get("metadata") or []:
            if isinstance(meta, dict):
                meta_name = str(meta.get("name") or "").lower()
                if "family" in meta_name or "department" in meta_name or "function" in meta_name:
                    val = meta.get("value")
                    if isinstance(val, str) and val.strip():
                        labels.append(val.strip())

        return ", ".join(labels) if labels else None

    def _collect_with_client(self, client: PoliteHttpClient) -> list[RawJobRecord]:
        records: list[RawJobRecord] = []

        for board in self._boards:
            token = board["token"]
            display_name = board.get("display_name") or token
            url = f"{self._base_url}/boards/{token}/jobs"
            try:
                data = client.get_json(url, params={"content": "true"})
            except httpx.HTTPError as exc:
                logger.warning("Failed fetching Greenhouse board %s: %s", token, exc)
                continue

            jobs = data.get("jobs", []) if isinstance(data, dict) else []
            vn_count = 0
            kept = 0

            for item in jobs:
                if not isinstance(item, dict):
                    continue
                if not self._is_vietnam_location(item):
                    continue
                vn_count += 1

                title = str(item.get("title") or "").strip()
                function_label = self._extract_function_label(item)
                if not self._it_filter.is_it_job(title=title, function_label=function_label):
                    continue

                job_id = str(item.get("id") or "").strip()
                if not job_id:
                    continue

                enriched_item = {
                    **item,
                    "_board_token": token,
                    "_company_display_name": display_name,
                }
                scrubbed = scrub_pii(enriched_item)
                scraped_at = datetime.now(UTC)
                scraped_date = scraped_at.astimezone(self._tz).date()
                job_url = str(
                    scrubbed.get("absolute_url")
                    or f"https://boards.greenhouse.io/{token}/jobs/{job_id}"
                )

                records.append(
                    RawJobRecord(
                        source=self.source_name,
                        source_job_id=f"{token}:{job_id}",
                        url=job_url,
                        scraped_at=scraped_at,
                        scraped_date=scraped_date,
                        content_hash=compute_content_hash(scrubbed),
                        payload=scrubbed,
                    )
                )
                kept += 1

            logger.info(
                "Greenhouse [%s]: total=%d, vn=%d, filtered_it=%d",
                token,
                len(jobs),
                vn_count,
                kept,
            )

        return records

    def fetch_jobs(self) -> list[RawJobRecord]:
        if self._external_client is not None:
            return self._collect_with_client(self._external_client)
        with self._build_client() as client:
            return self._collect_with_client(client)
