import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx
from psycopg.types.json import Jsonb

from src.config import Settings
from src.db.connection import get_connection

logger = logging.getLogger(__name__)

SHARP_DROP_RATIO = 0.50
MIN_HISTORY_DAYS_FOR_DROP_CHECK = 3
HIGH_MISSING_LOCATION_THRESHOLD = Decimal("0.2000")
MISSING_RATE_SPIKE_DELTA = Decimal("0.2000")
STALE_RUNNING_HOURS = 2


@dataclass(frozen=True)
class SourceMetricsSnapshot:
    source: str
    run_date: date
    extracted_count: int
    loaded_raw_count: int
    skipped_duplicate_count: int
    missing_salary_rate: Decimal | None
    missing_location_rate: Decimal | None


@dataclass(frozen=True)
class HistoricalBaseline:
    days_count: int
    avg_extracted: float | None
    avg_missing_salary_rate: Decimal | None
    avg_missing_location_rate: Decimal | None


@dataclass(frozen=True)
class ReportResult:
    run_date: date
    total_extracted: int
    total_loaded_raw: int
    stale_runs_cleaned: int
    alerts: list[dict[str, object]]


def evaluate_anomalies(
    current: SourceMetricsSnapshot,
    baseline: HistoricalBaseline,
) -> list[dict[str, object]]:
    """Evaluate anomaly rules defined in CLAUDE.md section 6 (pure, unit-testable)."""
    alerts: list[dict[str, object]] = []

    if current.extracted_count == 0:
        alerts.append(
            {
                "code": "zero_jobs",
                "source": current.source,
                "message": f"Source '{current.source}' extracted 0 jobs on {current.run_date}",
            }
        )

    if (
        baseline.days_count >= MIN_HISTORY_DAYS_FOR_DROP_CHECK
        and baseline.avg_extracted is not None
        and baseline.avg_extracted > 0
        and current.extracted_count < baseline.avg_extracted * SHARP_DROP_RATIO
    ):
        alerts.append(
            {
                "code": "sharp_drop_vs_7d_avg",
                "source": current.source,
                "current": current.extracted_count,
                "avg_7d": round(baseline.avg_extracted, 2),
                "message": (
                    f"Source '{current.source}' dropped sharply: {current.extracted_count} "
                    f"vs 7d avg {baseline.avg_extracted:.1f}"
                ),
            }
        )

    if (
        current.missing_location_rate is not None
        and current.missing_location_rate > HIGH_MISSING_LOCATION_THRESHOLD
    ):
        alerts.append(
            {
                "code": "high_missing_location_rate",
                "source": current.source,
                "rate": float(current.missing_location_rate),
                "message": (
                    f"Source '{current.source}' missing_location_rate="
                    f"{current.missing_location_rate} exceeds {HIGH_MISSING_LOCATION_THRESHOLD}"
                ),
            }
        )

    if (
        baseline.days_count >= MIN_HISTORY_DAYS_FOR_DROP_CHECK
        and current.missing_salary_rate is not None
        and baseline.avg_missing_salary_rate is not None
        and baseline.avg_missing_salary_rate < Decimal("0.9000")
        and (current.missing_salary_rate - baseline.avg_missing_salary_rate)
        > MISSING_RATE_SPIKE_DELTA
    ):
        alerts.append(
            {
                "code": "missing_salary_rate_spike",
                "source": current.source,
                "current_rate": float(current.missing_salary_rate),
                "avg_7d_rate": float(baseline.avg_missing_salary_rate),
                "message": (
                    f"Source '{current.source}' missing_salary_rate spiked from "
                    f"{baseline.avg_missing_salary_rate} to {current.missing_salary_rate}"
                ),
            }
        )

    return alerts


def cleanup_stale_running_runs(settings: Settings) -> int:
    """Mark zombie 'running' pipeline_runs older than STALE_RUNNING_HOURS as 'failed'."""
    cutoff = datetime.now(UTC) - timedelta(hours=STALE_RUNNING_HOURS)
    with get_connection(settings) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE ops.pipeline_runs
                SET
                    status = 'failed',
                    finished_at = now(),
                    error_message = COALESCE(error_message, 'stale_running_timeout')
                WHERE status = 'running'
                  AND started_at < %s
                """,
                (cutoff,),
            )
            cleaned = cur.rowcount
        conn.commit()
    return cleaned


def run_daily_report(
    settings: Settings,
    dag_id: str = "vn_it_jobs_daily",
    dag_run_id: str | None = None,
    run_date: date | None = None,
    dbt_models_passed: int | None = None,
    dbt_tests_failed: int | None = None,
) -> ReportResult:
    """Aggregate source runs for run_date, evaluate anomalies, and record ops summary."""
    now_utc = datetime.now(UTC)
    target_date = run_date or now_utc.astimezone(ZoneInfo(settings.tz)).date()
    effective_dag_run_id = dag_run_id or f"report__{now_utc.strftime('%Y%m%dT%H%M%S%fZ')}"

    stale_cleaned = cleanup_stale_running_runs(settings)
    if stale_cleaned > 0:
        logger.warning("Marked %d stale 'running' pipeline_runs as failed", stale_cleaned)

    all_alerts: list[dict[str, object]] = []
    total_extracted = 0
    total_loaded_raw = 0
    total_skipped = 0

    with get_connection(settings) as conn:
        with conn.cursor() as cur:
            # Latest successful run per source on target_date
            cur.execute(
                """
                SELECT DISTINCT ON (source)
                    run_id,
                    source,
                    extracted_count,
                    loaded_raw_count,
                    skipped_duplicate_count,
                    missing_salary_rate,
                    missing_location_rate
                FROM ops.pipeline_runs
                WHERE run_date = %s
                  AND source <> 'all'
                  AND status = 'success'
                ORDER BY source, run_id DESC
                """,
                (target_date,),
            )
            today_rows = cur.fetchall()

        if not today_rows:
            all_alerts.append(
                {
                    "code": "zero_jobs",
                    "source": "all",
                    "message": f"No successful source ingestion runs found on {target_date}",
                }
            )

        for row in today_rows:
            (
                src_run_id,
                source,
                extracted_count,
                loaded_raw_count,
                skipped_dup,
                missing_sal,
                missing_loc,
            ) = row
            total_extracted += int(extracted_count)
            total_loaded_raw += int(loaded_raw_count)
            total_skipped += int(skipped_dup)

            snapshot = SourceMetricsSnapshot(
                source=source,
                run_date=target_date,
                extracted_count=int(extracted_count),
                loaded_raw_count=int(loaded_raw_count),
                skipped_duplicate_count=int(skipped_dup),
                missing_salary_rate=missing_sal,
                missing_location_rate=missing_loc,
            )

            with conn.cursor() as cur:
                cur.execute(
                    """
                    WITH daily_latest AS (
                        SELECT DISTINCT ON (run_date)
                            run_date,
                            extracted_count,
                            missing_salary_rate,
                            missing_location_rate
                        FROM ops.pipeline_runs
                        WHERE source = %s
                          AND status = 'success'
                          AND run_date < %s
                          AND run_date >= %s - INTERVAL '7 days'
                        ORDER BY run_date, run_id DESC
                    )
                    SELECT
                        COUNT(*),
                        AVG(extracted_count)::float,
                        AVG(missing_salary_rate)::numeric(5,4),
                        AVG(missing_location_rate)::numeric(5,4)
                    FROM daily_latest
                    """,
                    (source, target_date, target_date),
                )
                base_row = cur.fetchone()

            baseline = HistoricalBaseline(
                days_count=int(base_row[0]) if base_row else 0,
                avg_extracted=base_row[1] if base_row else None,
                avg_missing_salary_rate=base_row[2] if base_row else None,
                avg_missing_location_rate=base_row[3] if base_row else None,
            )
            src_alerts = evaluate_anomalies(snapshot, baseline)
            all_alerts.extend(src_alerts)

            if src_alerts:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE ops.pipeline_runs SET alert_flags = %s WHERE run_id = %s",
                        (Jsonb(src_alerts), src_run_id),
                    )

        # Upsert daily aggregate summary row (source = 'all')
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO ops.pipeline_runs (
                    dag_id,
                    dag_run_id,
                    run_date,
                    source,
                    status,
                    started_at,
                    finished_at,
                    extracted_count,
                    loaded_raw_count,
                    skipped_duplicate_count,
                    dbt_models_passed,
                    dbt_tests_failed,
                    alert_flags
                )
                VALUES (%s, %s, %s, 'all', 'success', %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (dag_run_id, source)
                DO UPDATE SET
                    status = 'success',
                    finished_at = EXCLUDED.finished_at,
                    extracted_count = EXCLUDED.extracted_count,
                    loaded_raw_count = EXCLUDED.loaded_raw_count,
                    skipped_duplicate_count = EXCLUDED.skipped_duplicate_count,
                    dbt_models_passed = COALESCE(
                        EXCLUDED.dbt_models_passed, ops.pipeline_runs.dbt_models_passed
                    ),
                    dbt_tests_failed = COALESCE(
                        EXCLUDED.dbt_tests_failed, ops.pipeline_runs.dbt_tests_failed
                    ),
                    alert_flags = EXCLUDED.alert_flags
                """,
                (
                    dag_id,
                    effective_dag_run_id,
                    target_date,
                    now_utc,
                    datetime.now(UTC),
                    total_extracted,
                    total_loaded_raw,
                    total_skipped,
                    dbt_models_passed,
                    dbt_tests_failed,
                    Jsonb(all_alerts),
                ),
            )
        conn.commit()

    if all_alerts:
        for alert in all_alerts:
            logger.warning("PIPELINE ALERT [%s]: %s", alert["code"], alert["message"])
        if settings.alert_webhook_url:
            try:
                httpx.post(
                    settings.alert_webhook_url,
                    json={"run_date": str(target_date), "alerts": all_alerts},
                    timeout=10.0,
                )
            except httpx.HTTPError as exc:
                logger.warning("Failed sending alert webhook: %s", exc)

    return ReportResult(
        run_date=target_date,
        total_extracted=total_extracted,
        total_loaded_raw=total_loaded_raw,
        stale_runs_cleaned=stale_cleaned,
        alerts=all_alerts,
    )
