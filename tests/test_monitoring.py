from datetime import date
from decimal import Decimal

from src.monitoring.report import (
    HistoricalBaseline,
    SourceMetricsSnapshot,
    evaluate_anomalies,
)


def test_evaluate_anomalies_flags_zero_jobs() -> None:
    snap = SourceMetricsSnapshot(
        source="smartrecruiters",
        run_date=date(2026, 12, 31),
        extracted_count=0,
        loaded_raw_count=0,
        skipped_duplicate_count=0,
        missing_salary_rate=None,
        missing_location_rate=None,
    )
    alerts = evaluate_anomalies(snap, HistoricalBaseline(0, None, None, None))
    assert any(a["code"] == "zero_jobs" for a in alerts)


def test_evaluate_anomalies_flags_sharp_drop_vs_7d_avg() -> None:
    snap = SourceMetricsSnapshot(
        source="smartrecruiters",
        run_date=date(2026, 12, 31),
        extracted_count=40,
        loaded_raw_count=40,
        skipped_duplicate_count=0,
        missing_salary_rate=Decimal("1.0000"),
        missing_location_rate=Decimal("0.0000"),
    )
    baseline = HistoricalBaseline(
        days_count=5,
        avg_extracted=130.0,
        avg_missing_salary_rate=Decimal("1.0000"),
        avg_missing_location_rate=Decimal("0.0000"),
    )
    alerts = evaluate_anomalies(snap, baseline)
    codes = {a["code"] for a in alerts}
    assert "sharp_drop_vs_7d_avg" in codes
    assert "missing_salary_rate_spike" not in codes


def test_evaluate_anomalies_flags_high_missing_location_and_salary_spike() -> None:
    snap = SourceMetricsSnapshot(
        source="jobicy",
        run_date=date(2026, 12, 31),
        extracted_count=20,
        loaded_raw_count=20,
        skipped_duplicate_count=0,
        missing_salary_rate=Decimal("0.9500"),
        missing_location_rate=Decimal("0.3500"),
    )
    baseline = HistoricalBaseline(
        days_count=4,
        avg_extracted=22.0,
        avg_missing_salary_rate=Decimal("0.6000"),
        avg_missing_location_rate=Decimal("0.0500"),
    )
    alerts = evaluate_anomalies(snap, baseline)
    codes = {a["code"] for a in alerts}
    assert "high_missing_location_rate" in codes
    assert "missing_salary_rate_spike" in codes


def test_evaluate_anomalies_clean_when_healthy() -> None:
    snap = SourceMetricsSnapshot(
        source="smartrecruiters",
        run_date=date(2026, 12, 31),
        extracted_count=128,
        loaded_raw_count=128,
        skipped_duplicate_count=0,
        missing_salary_rate=Decimal("1.0000"),
        missing_location_rate=Decimal("0.0000"),
    )
    baseline = HistoricalBaseline(
        days_count=5,
        avg_extracted=125.0,
        avg_missing_salary_rate=Decimal("1.0000"),
        avg_missing_location_rate=Decimal("0.0000"),
    )
    assert evaluate_anomalies(snap, baseline) == []
