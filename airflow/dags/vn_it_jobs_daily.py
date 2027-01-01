"""Daily VN IT Job Market pipeline DAG.

Flow (per CLAUDE.md section 6):
    extract -> load_raw -> parse_features -> dbt_seed -> dbt_run -> dbt_test -> report
"""

from datetime import datetime, timedelta

import pendulum
from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.utils.trigger_rule import TriggerRule

VN_TZ = pendulum.timezone("Asia/Ho_Chi_Minh")
STAGING_DIR = "/tmp/vn_it_jobs/{{ ds_nodash }}"
DBT_RUN_TARGET = f"{STAGING_DIR}/dbt_run_target"
DBT_TEST_TARGET = f"{STAGING_DIR}/dbt_test_target"
DBT_FAILED_FLAG = f"{STAGING_DIR}/dbt_failed.flag"
APP_WORKDIR = "/opt/airflow/project"
DBT_BASE_FLAGS = (
    f"--project-dir {APP_WORKDIR}/dbt --profiles-dir {APP_WORKDIR}/dbt "
    "--log-path /tmp/dbt_logs"
)

default_args = {
    "owner": "data-engineering",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=15),
    "execution_timeout": timedelta(minutes=20),
}

with DAG(
    dag_id="vn_it_jobs_daily",
    description="Daily VN IT job market ingestion, dbt transformation, quality tests, and report",
    start_date=datetime(2026, 12, 1, tzinfo=VN_TZ),
    schedule="0 2 * * *",
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["vn-it-jobs", "dbt", "daily"],
) as dag:
    extract_smartrecruiters = BashOperator(
        task_id="extract_smartrecruiters",
        bash_command=(
            f"cd {APP_WORKDIR} && python -m src.cli extract "
            f"--source smartrecruiters --output {STAGING_DIR}/smartrecruiters.json"
        ),
    )

    load_raw_smartrecruiters = BashOperator(
        task_id="load_raw_smartrecruiters",
        bash_command=(
            f"cd {APP_WORKDIR} && python -m src.cli load-raw "
            f"--source smartrecruiters --input {STAGING_DIR}/smartrecruiters.json "
            "--dag-id {{ dag.dag_id }} --dag-run-id {{ run_id }} --run-date {{ ds }}"
        ),
    )

    extract_jobicy = BashOperator(
        task_id="extract_jobicy",
        bash_command=(
            f"cd {APP_WORKDIR} && python -m src.cli extract "
            f"--source jobicy --output {STAGING_DIR}/jobicy.json"
        ),
    )

    load_raw_jobicy = BashOperator(
        task_id="load_raw_jobicy",
        bash_command=(
            f"cd {APP_WORKDIR} && python -m src.cli load-raw "
            f"--source jobicy --input {STAGING_DIR}/jobicy.json "
            "--dag-id {{ dag.dag_id }} --dag-run-id {{ run_id }} --run-date {{ ds }}"
        ),
    )

    extract_greenhouse = BashOperator(
        task_id="extract_greenhouse",
        bash_command=(
            f"cd {APP_WORKDIR} && python -m src.cli extract "
            f"--source greenhouse --output {STAGING_DIR}/greenhouse.json"
        ),
    )

    load_raw_greenhouse = BashOperator(
        task_id="load_raw_greenhouse",
        bash_command=(
            f"cd {APP_WORKDIR} && python -m src.cli load-raw "
            f"--source greenhouse --input {STAGING_DIR}/greenhouse.json "
            "--dag-id {{ dag.dag_id }} --dag-run-id {{ run_id }} --run-date {{ ds }}"
        ),
    )

    parse_features = BashOperator(
        task_id="parse_features",
        bash_command=f"cd {APP_WORKDIR} && python -m src.cli parse",
    )

    dbt_seed = BashOperator(
        task_id="dbt_seed",
        bash_command=(
            f"mkdir -p {STAGING_DIR} && rm -f {DBT_FAILED_FLAG} && "
            f"cd {APP_WORKDIR} && "
            f"(dbt seed {DBT_BASE_FLAGS} --target-path {STAGING_DIR}/dbt_seed_target "
            f"|| (touch {DBT_FAILED_FLAG} && exit 1))"
        ),
    )

    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=(
            f"mkdir -p {DBT_RUN_TARGET} && cd {APP_WORKDIR} && "
            f"(dbt run {DBT_BASE_FLAGS} --target-path {DBT_RUN_TARGET} "
            f"|| (touch {DBT_FAILED_FLAG} && exit 1))"
        ),
    )

    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=(
            f"mkdir -p {DBT_TEST_TARGET} && cd {APP_WORKDIR} && "
            f"(dbt test {DBT_BASE_FLAGS} --target-path {DBT_TEST_TARGET} "
            f"|| (touch {DBT_FAILED_FLAG} && exit 1))"
        ),
    )

    report = BashOperator(
        task_id="report",
        trigger_rule=TriggerRule.ALL_DONE,
        bash_command=(
            f"cd {APP_WORKDIR} && "
            f'DBT_FAILED_ARG=""; '
            f'if [ -f "{DBT_FAILED_FLAG}" ]; then DBT_FAILED_ARG="--dbt-failed"; fi; '
            f"python -m src.cli report "
            "--dag-id {{ dag.dag_id }} --dag-run-id {{ run_id }} --run-date {{ ds }} "
            f"--dbt-run-results {DBT_RUN_TARGET}/run_results.json "
            f"--dbt-test-results {DBT_TEST_TARGET}/run_results.json "
            "$DBT_FAILED_ARG"
        ),
    )

    extract_smartrecruiters >> load_raw_smartrecruiters >> parse_features
    extract_jobicy >> load_raw_jobicy >> parse_features
    extract_greenhouse >> load_raw_greenhouse >> parse_features
    parse_features >> dbt_seed >> dbt_run >> dbt_test >> report
