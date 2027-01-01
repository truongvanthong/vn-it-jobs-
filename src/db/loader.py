import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

from src.config import Settings
from src.db.connection import get_connection
from src.ingestion.base import BaseJobSourceAdapter, RawJobRecord

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IngestionSummary:
    run_id: int
    dag_id: str
    dag_run_id: str
    run_date: date
    source: str
    status: str
    extracted_count: int
    loaded_raw_count: int
    skipped_duplicate_count: int
    missing_salary_rate: Decimal | None
    missing_location_rate: Decimal | None
    alert_flags: list[str]


def _compute_missing_rates(records: list[RawJobRecord]) -> tuple[Decimal | None, Decimal | None]:
    total = len(records)
    if total == 0:
        return None, None

    missing_salary = 0
    missing_location = 0
    for rec in records:
        payload = rec.payload
        has_salary = bool(
            payload.get("compensation")
            or payload.get("salaryMin")
            or payload.get("salaryMax")
            or payload.get("annualSalaryMin")
            or payload.get("annualSalaryMax")
        )
        if not has_salary:
            missing_salary += 1
        loc = payload.get("location") or {}
        has_location = bool(
            loc.get("city") or loc.get("country") or loc.get("name") or payload.get("jobGeo")
        )
        if not has_location:
            missing_location += 1

    salary_rate = Decimal(missing_salary) / Decimal(total)
    location_rate = Decimal(missing_location) / Decimal(total)
    return salary_rate.quantize(Decimal("0.0001")), location_rate.quantize(Decimal("0.0001"))


def load_records_into_raw(
    source: str,
    records: list[RawJobRecord],
    settings: Settings,
    dag_id: str = "manual_cli",
    dag_run_id: str | None = None,
    run_date: date | None = None,
) -> IngestionSummary:
    """Idempotently append pre-extracted RawJobRecords into raw.job_postings_raw."""
    now_utc = datetime.now(UTC)
    effective_run_date = run_date or now_utc.astimezone(ZoneInfo(settings.tz)).date()
    effective_dag_run_id = dag_run_id or f"{dag_id}__{now_utc.strftime('%Y%m%dT%H%M%S%fZ')}"

    with get_connection(settings) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO ops.pipeline_runs (
                    dag_id, dag_run_id, run_date, source, status, started_at
                )
                VALUES (%s, %s, %s, %s, 'running', %s)
                ON CONFLICT (dag_run_id, source)
                DO UPDATE SET
                    status = 'running',
                    started_at = EXCLUDED.started_at,
                    finished_at = NULL,
                    error_message = NULL
                RETURNING run_id
                """,
                (dag_id, effective_dag_run_id, effective_run_date, source, now_utc),
            )
            row = cur.fetchone()
            if row is None:
                raise RuntimeError("Failed to create pipeline_runs record")
            run_id = int(row[0])
        conn.commit()

        try:
            extracted_count = len(records)
            loaded_raw_count = 0

            with conn.cursor() as cur:
                for rec in records:
                    cur.execute(
                        """
                        INSERT INTO raw.job_postings_raw (
                            source,
                            source_job_id,
                            url,
                            scraped_at,
                            scraped_date,
                            content_hash,
                            payload,
                            pipeline_run_id
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (source, source_job_id, scraped_date) DO NOTHING
                        """,
                        (
                            rec.source,
                            rec.source_job_id,
                            rec.url,
                            rec.scraped_at,
                            rec.scraped_date,
                            rec.content_hash,
                            Jsonb(rec.payload),
                            run_id,
                        ),
                    )
                    loaded_raw_count += cur.rowcount

            skipped_duplicate_count = extracted_count - loaded_raw_count
            missing_salary_rate, missing_location_rate = _compute_missing_rates(records)
            alert_flags: list[str] = []
            if extracted_count == 0:
                alert_flags.append("zero_jobs")

            finished_at = datetime.now(UTC)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE ops.pipeline_runs
                    SET
                        status = 'success',
                        finished_at = %s,
                        extracted_count = %s,
                        loaded_raw_count = %s,
                        skipped_duplicate_count = %s,
                        missing_salary_rate = %s,
                        missing_location_rate = %s,
                        alert_flags = %s
                    WHERE run_id = %s
                    """,
                    (
                        finished_at,
                        extracted_count,
                        loaded_raw_count,
                        skipped_duplicate_count,
                        missing_salary_rate,
                        missing_location_rate,
                        Jsonb(alert_flags),
                        run_id,
                    ),
                )
            conn.commit()

            logger.info(
                "Run #%d (%s) complete: extracted=%d, loaded=%d, skipped_dup=%d",
                run_id,
                source,
                extracted_count,
                loaded_raw_count,
                skipped_duplicate_count,
            )
            return IngestionSummary(
                run_id=run_id,
                dag_id=dag_id,
                dag_run_id=effective_dag_run_id,
                run_date=effective_run_date,
                source=source,
                status="success",
                extracted_count=extracted_count,
                loaded_raw_count=loaded_raw_count,
                skipped_duplicate_count=skipped_duplicate_count,
                missing_salary_rate=missing_salary_rate,
                missing_location_rate=missing_location_rate,
                alert_flags=alert_flags,
            )
        except Exception as exc:
            conn.rollback()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE ops.pipeline_runs
                    SET
                        status = 'failed',
                        finished_at = %s,
                        error_message = %s
                    WHERE run_id = %s
                    """,
                    (datetime.now(UTC), str(exc)[:2000], run_id),
                )
            conn.commit()
            logger.exception("Run #%d (%s) failed", run_id, source)
            raise


def run_ingestion(
    adapter: BaseJobSourceAdapter,
    settings: Settings,
    dag_id: str = "manual_cli",
    dag_run_id: str | None = None,
) -> IngestionSummary:
    """Fetch from adapter and idempotently append into raw.job_postings_raw."""
    records = adapter.fetch_jobs()
    return load_records_into_raw(
        source=adapter.source_name,
        records=records,
        settings=settings,
        dag_id=dag_id,
        dag_run_id=dag_run_id,
    )
