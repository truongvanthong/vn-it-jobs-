import argparse
import json
import logging
import sys
from datetime import date
from pathlib import Path

from src.config import Settings, load_yaml_config
from src.db.connection import get_connection
from src.db.enricher import apply_sql_init_scripts, run_feature_parsing
from src.db.loader import load_records_into_raw, run_ingestion
from src.ingestion.base import BaseJobSourceAdapter, RawJobRecord
from src.ingestion.greenhouse import GreenhouseAdapter
from src.ingestion.it_filter import ITJobFilter
from src.ingestion.jobicy import JobicyAdapter
from src.ingestion.smartrecruiters import SmartRecruitersAdapter
from src.monitoring.report import run_daily_report
from src.rag.indexer import run_rag_indexing

SUPPORTED_SOURCES = ["smartrecruiters", "jobicy", "greenhouse"]


def _build_adapter(source: str, settings: Settings) -> BaseJobSourceAdapter:
    sources_cfg = load_yaml_config("sources.yaml")
    it_filter_cfg = load_yaml_config("it_filter.yaml")
    it_filter = ITJobFilter(it_filter_cfg)

    if source == "smartrecruiters":
        if "smartrecruiters" not in sources_cfg:
            raise ValueError("Missing 'smartrecruiters' section in config/sources.yaml")
        return SmartRecruitersAdapter(
            source_config=sources_cfg["smartrecruiters"],
            it_filter=it_filter,
            user_agent=settings.app_user_agent,
            tz_name=settings.tz,
        )

    if source == "jobicy":
        if "jobicy" not in sources_cfg:
            raise ValueError("Missing 'jobicy' section in config/sources.yaml")
        return JobicyAdapter(
            source_config=sources_cfg["jobicy"],
            it_filter=it_filter,
            user_agent=settings.app_user_agent,
            tz_name=settings.tz,
        )

    if source == "greenhouse":
        if "greenhouse" not in sources_cfg:
            raise ValueError("Missing 'greenhouse' section in config/sources.yaml")
        return GreenhouseAdapter(
            source_config=sources_cfg["greenhouse"],
            it_filter=it_filter,
            user_agent=settings.app_user_agent,
            tz_name=settings.tz,
        )

    raise ValueError(f"Unsupported source: {source}")


def _cmd_extract(args: argparse.Namespace, settings: Settings) -> int:
    adapter = _build_adapter(args.source, settings)
    records = adapter.fetch_jobs()
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = [rec.model_dump(mode="json") for rec in records]
    out_path.write_text(json.dumps(serialized, ensure_ascii=False), encoding="utf-8")
    print(f"source={args.source} extracted={len(records)} output={out_path}")
    return 0


def _cmd_load_raw(args: argparse.Namespace, settings: Settings) -> int:
    in_path = Path(args.input)
    raw_items = json.loads(in_path.read_text(encoding="utf-8"))
    records = [RawJobRecord.model_validate(item) for item in raw_items]
    target_date = date.fromisoformat(args.run_date) if args.run_date else None
    summary = load_records_into_raw(
        source=args.source,
        records=records,
        settings=settings,
        dag_id=args.dag_id,
        dag_run_id=args.dag_run_id,
        run_date=target_date,
    )
    print(
        f"run_id={summary.run_id} source={summary.source} run_date={summary.run_date} "
        f"status={summary.status} extracted={summary.extracted_count} "
        f"loaded_raw={summary.loaded_raw_count} skipped_dup={summary.skipped_duplicate_count}"
    )
    return 0


def _cmd_ingest(args: argparse.Namespace, settings: Settings) -> int:
    adapter = _build_adapter(args.source, settings)
    summary = run_ingestion(
        adapter=adapter,
        settings=settings,
        dag_id=args.dag_id,
        dag_run_id=args.dag_run_id,
    )
    print(
        f"run_id={summary.run_id} source={summary.source} run_date={summary.run_date} "
        f"status={summary.status} extracted={summary.extracted_count} "
        f"loaded_raw={summary.loaded_raw_count} skipped_dup={summary.skipped_duplicate_count} "
        f"missing_salary_rate={summary.missing_salary_rate} "
        f"missing_location_rate={summary.missing_location_rate}"
    )
    return 0


def _cmd_parse(args: argparse.Namespace, settings: Settings) -> int:
    summary = run_feature_parsing(settings=settings, force_reparse=args.force)
    print(
        f"parser_version={summary.parser_version} scanned={summary.total_scanned} "
        f"parsed={summary.parsed_count} with_salary={summary.with_salary_count}"
    )
    return 0


def _cmd_report(args: argparse.Namespace, settings: Settings) -> int:
    target_date = date.fromisoformat(args.run_date) if args.run_date else None
    result = run_daily_report(
        settings=settings,
        dag_id=args.dag_id,
        dag_run_id=args.dag_run_id,
        run_date=target_date,
        dbt_models_passed=args.dbt_models_passed,
        dbt_tests_failed=args.dbt_tests_failed,
        dbt_run_results_path=args.dbt_run_results,
        dbt_test_results_path=args.dbt_test_results,
        dbt_failed=args.dbt_failed,
    )
    print(
        f"run_date={result.run_date} status={result.status} "
        f"total_extracted={result.total_extracted} "
        f"total_loaded_raw={result.total_loaded_raw} "
        f"dbt_models_passed={result.dbt_models_passed} "
        f"dbt_tests_failed={result.dbt_tests_failed} "
        f"stale_cleaned={result.stale_runs_cleaned} "
        f"alerts={len(result.alerts)}"
    )
    return 0


def _cmd_init_db(settings: Settings) -> int:
    apply_sql_init_scripts(settings)
    print("Initialized warehouse schemas and raw/ops tables successfully.")
    return 0


def _cmd_index_rag(args: argparse.Namespace, settings: Settings) -> int:
    summary = run_rag_indexing(settings=settings, force_reindex=args.force)
    print(
        f"active_jobs={summary.total_active_jobs} embedded={summary.embedded_count} "
        f"skipped_unchanged={summary.skipped_unchanged_count} "
        f"collection_vectors={summary.collection_total_vectors}"
    )
    return 0


def _cmd_status(settings: Settings) -> int:
    with get_connection(settings) as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT source, scraped_date, COUNT(*)
            FROM raw.job_postings_raw
            GROUP BY source, scraped_date
            ORDER BY scraped_date DESC, source
            LIMIT 10
            """
        )
        raw_rows = cur.fetchall()

        cur.execute(
            """
            SELECT run_id, run_date, source, status, extracted_count,
                   loaded_raw_count, skipped_duplicate_count, started_at
            FROM ops.pipeline_runs
            ORDER BY run_id DESC
            LIMIT 10
            """
        )
        run_rows = cur.fetchall()

    print("=== raw.job_postings_raw (by source, scraped_date) ===")
    if not raw_rows:
        print("(empty)")
    for source, scraped_date, cnt in raw_rows:
        print(f"  {scraped_date} | {source} | count={cnt}")

    print("\n=== ops.pipeline_runs (latest 10) ===")
    if not run_rows:
        print("(empty)")
    for r in run_rows:
        print(
            f"  run_id={r[0]} date={r[1]} source={r[2]} status={r[3]} "
            f"extracted={r[4]} loaded={r[5]} skipped_dup={r[6]} started_at={r[7]}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )
    parser = argparse.ArgumentParser(prog="vn-it-jobs")
    subparsers = parser.add_subparsers(dest="command", required=True)

    extract_parser = subparsers.add_parser("extract", help="Extract raw records to JSON file")
    extract_parser.add_argument("--source", required=True, choices=SUPPORTED_SOURCES)
    extract_parser.add_argument("--output", required=True, help="Output JSON file path")

    load_parser = subparsers.add_parser("load-raw", help="Load JSON file idempotently into raw")
    load_parser.add_argument("--source", required=True, choices=SUPPORTED_SOURCES)
    load_parser.add_argument("--input", required=True, help="Input JSON file path")
    load_parser.add_argument("--dag-id", default="manual_cli")
    load_parser.add_argument("--dag-run-id", default=None)
    load_parser.add_argument("--run-date", default=None, help="YYYY-MM-DD")

    ingest_parser = subparsers.add_parser("ingest", help="Extract and load source into raw layer")
    ingest_parser.add_argument("--source", required=True, choices=SUPPORTED_SOURCES)
    ingest_parser.add_argument("--dag-id", default="manual_cli")
    ingest_parser.add_argument("--dag-run-id", default=None)

    parse_parser = subparsers.add_parser(
        "parse", help="Parse salary and skills into raw.job_extracted_features"
    )
    parse_parser.add_argument("--force", action="store_true")

    report_parser = subparsers.add_parser("report", help="Run anomaly detection and ops summary")
    report_parser.add_argument("--dag-id", default="vn_it_jobs_daily")
    report_parser.add_argument("--dag-run-id", default=None)
    report_parser.add_argument("--run-date", default=None, help="YYYY-MM-DD")
    report_parser.add_argument(
        "--dbt-run-results", default=None, help="Path to dbt run run_results.json"
    )
    report_parser.add_argument(
        "--dbt-test-results", default=None, help="Path to dbt test run_results.json"
    )
    report_parser.add_argument(
        "--dbt-failed",
        action="store_true",
        help="Mark report status as failed when dbt step exited non-zero",
    )
    report_parser.add_argument("--dbt-models-passed", type=int, default=None)
    report_parser.add_argument("--dbt-tests-failed", type=int, default=None)

    index_rag_parser = subparsers.add_parser(
        "index-rag", help="Embed and upsert active marts jobs into Qdrant"
    )
    index_rag_parser.add_argument("--force", action="store_true")

    subparsers.add_parser("init-db", help="Idempotently bootstrap warehouse schemas and tables")
    subparsers.add_parser("status", help="Show raw row counts and latest pipeline runs")

    args = parser.parse_args(argv)
    settings = Settings()

    if args.command == "init-db":
        return _cmd_init_db(settings)
    if args.command == "index-rag":
        return _cmd_index_rag(args, settings)
    if args.command == "extract":
        return _cmd_extract(args, settings)
    if args.command == "load-raw":
        return _cmd_load_raw(args, settings)
    if args.command == "ingest":
        return _cmd_ingest(args, settings)
    if args.command == "parse":
        return _cmd_parse(args, settings)
    if args.command == "report":
        return _cmd_report(args, settings)
    if args.command == "status":
        return _cmd_status(settings)
    return 1


if __name__ == "__main__":
    sys.exit(main())
