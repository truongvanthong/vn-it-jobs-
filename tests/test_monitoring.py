import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from src.config import Settings
from src.monitoring.report import (
    HistoricalBaseline,
    SourceMetricsSnapshot,
    evaluate_anomalies,
    parse_dbt_run_results,
    run_daily_report,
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


def test_parse_dbt_run_results_reads_real_pass_and_fail_counts(tmp_path: Path) -> None:
    run_file = tmp_path / "dbt_run_results.json"
    test_file = tmp_path / "dbt_test_results.json"

    run_file.write_text(
        json.dumps(
            {
                "results": [
                    {"unique_id": "model.vn_it_jobs.stg_job_postings", "status": "success"},
                    {"unique_id": "model.vn_it_jobs.fact_job_posting", "status": "success"},
                    {"unique_id": "model.vn_it_jobs.dim_company", "status": "error"},
                    {"unique_id": "seed.vn_it_jobs.fx_rates", "status": "success"},
                ]
            }
        ),
        encoding="utf-8",
    )
    test_file.write_text(
        json.dumps(
            {
                "results": [
                    {"unique_id": "test.vn_it_jobs.not_null_fact_job_key", "status": "pass"},
                    {"unique_id": "test.vn_it_jobs.unique_fact_job_key", "status": "fail"},
                    {"unique_id": "test.vn_it_jobs.salary_bounds", "status": "error"},
                    {"unique_id": "test.vn_it_jobs.warn_only_check", "status": "warn"},
                ]
            }
        ),
        encoding="utf-8",
    )

    summary = parse_dbt_run_results(run_results_path=run_file, test_results_path=test_file)
    assert summary.models_passed == 2
    assert summary.models_failed == 1
    assert summary.tests_passed == 1
    assert summary.tests_failed == 2
    assert set(summary.failed_nodes) == {
        "model.vn_it_jobs.dim_company",
        "test.vn_it_jobs.unique_fact_job_key",
        "test.vn_it_jobs.salary_bounds",
    }


def test_parse_dbt_run_results_missing_files_returns_none_not_zero(tmp_path: Path) -> None:
    summary = parse_dbt_run_results(
        run_results_path=tmp_path / "does_not_exist_run.json",
        test_results_path=tmp_path / "does_not_exist_test.json",
    )
    assert summary.models_passed is None
    assert summary.models_failed == 0
    assert summary.tests_passed is None
    assert summary.tests_failed is None


class _FakeCursor:
    def __init__(self, source_rows: list[tuple], executed: list[tuple[str, tuple]]) -> None:
        self._source_rows = source_rows
        self._executed = executed
        self._last_sql = ""
        self.rowcount = 0

    def __enter__(self) -> "_FakeCursor":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, sql: str, params: tuple = ()) -> None:
        self._last_sql = sql
        self._executed.append((sql, params))

    def fetchall(self) -> list[tuple]:
        if "SELECT DISTINCT ON (source)" in self._last_sql:
            return self._source_rows
        return []

    def fetchone(self) -> tuple | None:
        if "WITH daily_latest AS" in self._last_sql:
            return (0, None, None, None)
        return None


class _FakeConn:
    def __init__(self, source_rows: list[tuple], executed: list[tuple[str, tuple]]) -> None:
        self._source_rows = source_rows
        self._executed = executed

    def __enter__(self) -> "_FakeConn":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self._source_rows, self._executed)

    def commit(self) -> None:
        return None


def test_run_daily_report_records_failed_status_when_dbt_tests_fail(tmp_path: Path) -> None:
    run_file = tmp_path / "run_results.json"
    test_file = tmp_path / "test_results.json"
    run_file.write_text(
        json.dumps(
            {
                "results": [
                    {"unique_id": "model.vn_it_jobs.fact_job_posting", "status": "success"},
                    {"unique_id": "model.vn_it_jobs.dim_company", "status": "success"},
                ]
            }
        ),
        encoding="utf-8",
    )
    test_file.write_text(
        json.dumps(
            {
                "results": [
                    {"unique_id": "test.vn_it_jobs.not_null_job_key", "status": "pass"},
                    {"unique_id": "test.vn_it_jobs.assert_salary_min_le_max", "status": "fail"},
                ]
            }
        ),
        encoding="utf-8",
    )

    executed: list[tuple[str, tuple]] = []
    source_rows = [
        (1, "smartrecruiters", 126, 0, 126, Decimal("1.0000"), Decimal("0.0000")),
        (2, "greenhouse", 27, 27, 0, Decimal("1.0000"), Decimal("0.0000")),
    ]
    fake_conn = _FakeConn(source_rows, executed)

    with (
        patch("src.monitoring.report.cleanup_stale_running_runs", return_value=0),
        patch("src.monitoring.report.get_connection", return_value=fake_conn),
    ):
        result = run_daily_report(
            settings=Settings(),
            dag_id="vn_it_jobs_daily",
            dag_run_id="test_run_fail",
            run_date=date(2027, 1, 1),
            dbt_run_results_path=run_file,
            dbt_test_results_path=test_file,
            dbt_failed=True,
        )

    assert result.status == "failed"
    assert result.dbt_models_passed == 2
    assert result.dbt_tests_failed == 1
    assert any(a["code"] == "dbt_test_failed" for a in result.alerts)

    insert_calls = [params for sql, params in executed if "INSERT INTO ops.pipeline_runs" in sql]
    assert len(insert_calls) == 1
    params = insert_calls[0]
    # (dag_id, dag_run_id, run_date, status, started_at, finished_at, extracted, loaded,
    #  skipped, dbt_models_passed, dbt_tests_failed, alert_flags, error_message)
    assert params[3] == "failed"
    assert params[9] == 2
    assert params[10] == 1
    assert params[12] == "dbt_tests_failed=1"


def test_run_daily_report_records_failed_when_dbt_crashed_without_artifacts(tmp_path: Path) -> None:
    executed: list[tuple[str, tuple]] = []
    source_rows = [(1, "jobicy", 16, 16, 0, Decimal("0.9375"), Decimal("0.0000"))]
    fake_conn = _FakeConn(source_rows, executed)

    with (
        patch("src.monitoring.report.cleanup_stale_running_runs", return_value=0),
        patch("src.monitoring.report.get_connection", return_value=fake_conn),
    ):
        result = run_daily_report(
            settings=Settings(),
            dag_id="vn_it_jobs_daily",
            dag_run_id="test_run_crash",
            run_date=date(2027, 1, 1),
            dbt_run_results_path=tmp_path / "missing_run.json",
            dbt_test_results_path=tmp_path / "missing_test.json",
            dbt_failed=True,
        )

    assert result.status == "failed"
    assert result.dbt_models_passed is None
    assert result.dbt_tests_failed is None
    assert any(a["code"] == "dbt_execution_failed" for a in result.alerts)


def test_run_daily_report_records_success_when_all_dbt_tests_pass(tmp_path: Path) -> None:
    run_file = tmp_path / "run_results.json"
    test_file = tmp_path / "test_results.json"
    run_file.write_text(
        json.dumps(
            {
                "results": [
                    {"unique_id": "model.vn_it_jobs.fact_job_posting", "status": "success"},
                ]
            }
        ),
        encoding="utf-8",
    )
    test_file.write_text(
        json.dumps(
            {
                "results": [
                    {"unique_id": "test.vn_it_jobs.not_null_job_key", "status": "pass"},
                    {"unique_id": "test.vn_it_jobs.unique_job_key", "status": "pass"},
                ]
            }
        ),
        encoding="utf-8",
    )

    executed: list[tuple[str, tuple]] = []
    source_rows = [(1, "jobicy", 16, 16, 0, Decimal("0.9375"), Decimal("0.0000"))]
    fake_conn = _FakeConn(source_rows, executed)

    with (
        patch("src.monitoring.report.cleanup_stale_running_runs", return_value=0),
        patch("src.monitoring.report.get_connection", return_value=fake_conn),
    ):
        result = run_daily_report(
            settings=Settings(),
            dag_id="vn_it_jobs_daily",
            dag_run_id="test_run_ok",
            run_date=date(2027, 1, 1),
            dbt_run_results_path=run_file,
            dbt_test_results_path=test_file,
            dbt_failed=False,
        )

    assert result.status == "success"
    assert result.dbt_models_passed == 1
    assert result.dbt_tests_failed == 0
    assert result.alerts == []
