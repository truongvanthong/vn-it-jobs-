import argparse
import logging
import sys

from src.config import Settings, load_yaml_config
from src.db.connection import get_connection
from src.db.enricher import run_feature_parsing
from src.db.loader import run_ingestion
from src.ingestion.base import BaseJobSourceAdapter
from src.ingestion.it_filter import ITJobFilter
from src.ingestion.jobicy import JobicyAdapter
from src.ingestion.smartrecruiters import SmartRecruitersAdapter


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

    raise ValueError(f"Unsupported source: {source}")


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

    ingest_parser = subparsers.add_parser("ingest", help="Run source ingestion into raw layer")
    ingest_parser.add_argument(
        "--source",
        required=True,
        choices=["smartrecruiters", "jobicy"],
        help="Configured job source name",
    )
    ingest_parser.add_argument("--dag-id", default="manual_cli")
    ingest_parser.add_argument("--dag-run-id", default=None)

    parse_parser = subparsers.add_parser(
        "parse", help="Parse salary and skills into raw.job_extracted_features"
    )
    parse_parser.add_argument(
        "--force",
        action="store_true",
        help="Reparse all rows regardless of parser_version",
    )

    subparsers.add_parser("status", help="Show raw row counts and latest pipeline runs")

    args = parser.parse_args(argv)
    settings = Settings()

    if args.command == "ingest":
        return _cmd_ingest(args, settings)
    if args.command == "parse":
        return _cmd_parse(args, settings)
    if args.command == "status":
        return _cmd_status(settings)
    return 1


if __name__ == "__main__":
    sys.exit(main())
