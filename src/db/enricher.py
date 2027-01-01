import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from psycopg.types.json import Jsonb

from src.config import PROJECT_ROOT, Settings, load_yaml_config
from src.db.connection import get_connection
from src.parsing.salary import ParsedSalary, parse_salary_string, parse_structured_salary
from src.parsing.skills import SkillExtractor

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParseSummary:
    parser_version: str
    total_scanned: int
    parsed_count: int
    with_salary_count: int


def _extract_fragments_and_salary(
    source: str, payload: dict[str, Any]
) -> tuple[list[str], ParsedSalary]:
    if source == "smartrecruiters":
        title = str(payload.get("name") or "")
        sections = (payload.get("jobAd") or {}).get("sections") or {}
        fragments = [
            title,
            str((sections.get("jobDescription") or {}).get("text") or ""),
            str((sections.get("qualifications") or {}).get("text") or ""),
            str((sections.get("additionalInformation") or {}).get("text") or ""),
        ]
        comp = payload.get("compensation")
        if isinstance(comp, dict):
            salary = parse_structured_salary(
                min_val=comp.get("min"),
                max_val=comp.get("max"),
                currency=comp.get("currency"),
                period=comp.get("period"),
            )
        elif isinstance(comp, str):
            salary = parse_salary_string(comp)
        else:
            salary = parse_salary_string(None)
        return fragments, salary

    if source == "jobicy":
        title = str(payload.get("jobTitle") or "")
        fragments = [
            title,
            str(payload.get("jobExcerpt") or ""),
            str(payload.get("jobDescription") or ""),
        ]
        salary = parse_structured_salary(
            min_val=payload.get("annualSalaryMin") or payload.get("salaryMin"),
            max_val=payload.get("annualSalaryMax") or payload.get("salaryMax"),
            currency=payload.get("salaryCurrency"),
            period=payload.get("salaryPeriod") or "yearly",
        )
        return fragments, salary

    if source == "greenhouse":
        title = str(payload.get("title") or "")
        content = str(payload.get("content") or "")
        pay_ranges = payload.get("pay_input_ranges")
        if isinstance(pay_ranges, list) and pay_ranges and isinstance(pay_ranges[0], dict):
            first_range = pay_ranges[0]
            min_cents = first_range.get("min_cents")
            max_cents = first_range.get("max_cents")
            salary = parse_structured_salary(
                min_val=(min_cents / 100) if isinstance(min_cents, int | float) else None,
                max_val=(max_cents / 100) if isinstance(max_cents, int | float) else None,
                currency=first_range.get("currency_type"),
                period="yearly",
            )
        else:
            salary = parse_salary_string(None)
        return [title, content], salary

    # Generic fallback for future adapters
    title = str(payload.get("title") or payload.get("name") or "")
    desc = str(payload.get("description") or "")
    salary_field = payload.get("salary")
    salary = parse_salary_string(salary_field if isinstance(salary_field, str) else None)
    return [title, desc], salary


def apply_sql_init_scripts(settings: Settings) -> None:
    """Idempotently execute all SQL bootstrap scripts in sql/init/."""
    sql_dir = PROJECT_ROOT / "sql" / "init"
    sql_files = sorted(Path(sql_dir).glob("*.sql"))
    with get_connection(settings) as conn:
        with conn.cursor() as cur:
            for sql_file in sql_files:
                cur.execute(sql_file.read_text(encoding="utf-8"))
        conn.commit()


def run_feature_parsing(settings: Settings, force_reparse: bool = False) -> ParseSummary:
    """Parse raw.job_postings_raw into raw.job_extracted_features idempotently."""
    apply_sql_init_scripts(settings)

    skills_cfg = load_yaml_config("skills.yaml")
    extractor = SkillExtractor(skills_cfg)
    parser_version = extractor.parser_version

    with get_connection(settings) as conn:
        with conn.cursor() as cur:
            if force_reparse:
                cur.execute(
                    """
                    SELECT raw_id, source, payload
                    FROM raw.job_postings_raw
                    ORDER BY raw_id
                    """
                )
            else:
                cur.execute(
                    """
                    SELECT r.raw_id, r.source, r.payload
                    FROM raw.job_postings_raw r
                    LEFT JOIN raw.job_extracted_features f
                        ON f.raw_id = r.raw_id
                    WHERE f.raw_id IS NULL OR f.parser_version <> %s
                    ORDER BY r.raw_id
                    """,
                    (parser_version,),
                )
            rows = cur.fetchall()

        parsed_count = 0
        with_salary_count = 0
        now_utc = datetime.now(UTC)

        with conn.cursor() as cur:
            for raw_id, source, payload in rows:
                fragments, parsed_salary = _extract_fragments_and_salary(source, payload)
                skills = extractor.extract(*fragments)
                if (
                    parsed_salary.salary_min_orig is not None
                    or parsed_salary.salary_max_orig is not None
                ):
                    with_salary_count += 1

                cur.execute(
                    """
                    INSERT INTO raw.job_extracted_features (
                        raw_id,
                        parser_version,
                        salary_raw,
                        salary_min_orig,
                        salary_max_orig,
                        salary_currency,
                        salary_period,
                        extracted_skills,
                        parsed_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (raw_id)
                    DO UPDATE SET
                        parser_version = EXCLUDED.parser_version,
                        salary_raw = EXCLUDED.salary_raw,
                        salary_min_orig = EXCLUDED.salary_min_orig,
                        salary_max_orig = EXCLUDED.salary_max_orig,
                        salary_currency = EXCLUDED.salary_currency,
                        salary_period = EXCLUDED.salary_period,
                        extracted_skills = EXCLUDED.extracted_skills,
                        parsed_at = EXCLUDED.parsed_at
                    """,
                    (
                        raw_id,
                        parser_version,
                        parsed_salary.salary_raw,
                        parsed_salary.salary_min_orig,
                        parsed_salary.salary_max_orig,
                        parsed_salary.salary_currency,
                        parsed_salary.salary_period,
                        Jsonb(skills),
                        now_utc,
                    ),
                )
                parsed_count += 1
        conn.commit()

    logger.info(
        "Parsed features (version=%s): scanned=%d, parsed=%d, with_salary=%d",
        parser_version,
        len(rows),
        parsed_count,
        with_salary_count,
    )
    return ParseSummary(
        parser_version=parser_version,
        total_scanned=len(rows),
        parsed_count=parsed_count,
        with_salary_count=with_salary_count,
    )
