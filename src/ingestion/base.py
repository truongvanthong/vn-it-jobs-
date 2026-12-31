from abc import ABC, abstractmethod
from datetime import date, datetime
import hashlib
import json
from typing import Any

from pydantic import BaseModel, Field


class RawJobRecord(BaseModel):
    """Canonical envelope stored in raw.job_postings_raw."""

    source: str = Field(min_length=1)
    source_job_id: str = Field(min_length=1)
    url: str = Field(min_length=1)
    scraped_at: datetime
    scraped_date: date
    content_hash: str = Field(min_length=64, max_length=64)
    payload: dict[str, Any]


def compute_content_hash(payload: dict[str, Any]) -> str:
    """Return deterministic SHA-256 hex digest of a JSON-serializable payload."""
    canonical = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class BaseJobSourceAdapter(ABC):
    """Common interface implemented by every legal job source adapter."""

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Stable identifier for this source (e.g. 'smartrecruiters')."""

    @abstractmethod
    def fetch_jobs(self) -> list[RawJobRecord]:
        """Fetch raw job postings, scrub PII, and return RawJobRecord entries."""
