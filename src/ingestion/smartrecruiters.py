from datetime import UTC, datetime
import logging
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from src.ingestion.base import BaseJobSourceAdapter, RawJobRecord, compute_content_hash
from src.ingestion.http_client import PoliteHttpClient
from src.ingestion.it_filter import ITJobFilter
from src.ingestion.pii import scrub_pii

logger = logging.getLogger(__name__)


class SmartRecruitersAdapter(BaseJobSourceAdapter):
    """Adapter for SmartRecruiters official Public Posting API (filtered to Vietnam IT jobs)."""

    def __init__(
        self,
        source_config: dict[str, Any],
        it_filter: ITJobFilter,
        user_agent: str,
        tz_name: str = "Asia/Ho_Chi_Minh",
        http_client: PoliteHttpClient | None = None,
    ) -> None:
        self._base_url: str = source_config["base_url"].rstrip("/")
        self._country: str = source_config.get("country", "vn")
        self._page_size: int = int(source_config.get("page_size", 100))
        self._companies: list[dict[str, str]] = source_config.get("companies", [])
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
        return "smartrecruiters"

    def _build_client(self) -> PoliteHttpClient:
        return PoliteHttpClient(
            user_agent=self._user_agent,
            rate_limit_rps=self._rate_limit_rps,
            max_retries=self._max_retries,
            connect_timeout=self._connect_timeout,
            read_timeout=self._read_timeout,
        )

    def _list_company_postings(
        self, client: PoliteHttpClient, company_id: str
    ) -> list[dict[str, Any]]:
        postings: list[dict[str, Any]] = []
        offset = 0
        url = f"{self._base_url}/companies/{company_id}/postings"

        while True:
            payload = client.get_json(
                url,
                params={"country": self._country, "limit": self._page_size, "offset": offset},
            )
            batch = payload.get("content", [])
            total_found = int(payload.get("totalFound", len(batch)))
            postings.extend(batch)
            offset += len(batch)
            if not batch or offset >= total_found:
                break

        return postings

    def _fetch_posting_detail(
        self, client: PoliteHttpClient, company_id: str, posting_id: str
    ) -> dict[str, Any]:
        url = f"{self._base_url}/companies/{company_id}/postings/{posting_id}"
        return client.get_json(url)

    def _collect_with_client(self, client: PoliteHttpClient) -> list[RawJobRecord]:
        records: list[RawJobRecord] = []

        for company in self._companies:
            company_id = company["id"]
            try:
                listings = self._list_company_postings(client, company_id)
            except httpx.HTTPError as exc:
                logger.warning("Failed listing postings for %s: %s", company_id, exc)
                continue

            it_listings = [
                item
                for item in listings
                if self._it_filter.is_it_job(
                    title=item.get("name", ""),
                    function_label=(item.get("function") or {}).get("label"),
                )
            ]
            logger.info(
                "SmartRecruiters [%s]: total_vn=%d, filtered_it=%d",
                company_id,
                len(listings),
                len(it_listings),
            )

            for item in it_listings:
                posting_id = str(item["id"])
                try:
                    detail = self._fetch_posting_detail(client, company_id, posting_id)
                except httpx.HTTPError as exc:
                    logger.warning(
                        "Failed fetching detail for %s:%s: %s", company_id, posting_id, exc
                    )
                    continue

                scrubbed = scrub_pii(detail)
                scraped_at = datetime.now(UTC)
                scraped_date = scraped_at.astimezone(self._tz).date()
                posting_url = (
                    scrubbed.get("postingUrl")
                    or f"https://jobs.smartrecruiters.com/{company_id}/{posting_id}"
                )

                records.append(
                    RawJobRecord(
                        source=self.source_name,
                        source_job_id=f"{company_id}:{posting_id}",
                        url=posting_url,
                        scraped_at=scraped_at,
                        scraped_date=scraped_date,
                        content_hash=compute_content_hash(scrubbed),
                        payload=scrubbed,
                    )
                )

        return records

    def fetch_jobs(self) -> list[RawJobRecord]:
        if self._external_client is not None:
            return self._collect_with_client(self._external_client)
        with self._build_client() as client:
            return self._collect_with_client(client)
