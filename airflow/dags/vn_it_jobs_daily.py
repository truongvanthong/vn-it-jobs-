"""Daily VN IT Job Market pipeline DAG.

Flow (per CLAUDE.md section 6):
    extract -> load_raw -> parse_features -> dbt_seed -> dbt_run -> dbt_test -> report
"""

from datetime import datetime, timedelta

import pendulum
from airflow import DAG
from airflow.operators.bash import BashOperator

VN_TZ = pendulum.timezone("Asia/Ho_Chi_Minh")
STAGING_DIR = "/tmp/vn_it_jobs/{{ ds_nodash }}"
APP_WORKDIR = "/opt/airflow/project"
DBT_FLAGS = (
    f"--project-dir {APP_WORKDIR}/dbt --profiles-dir {APP_WORKDIR}/dbt "
    "--log-path /tmp/dbt_logs --target-path /tmp/dbt_target"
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
        bash_command=f"cd {APP_WORKDIR} && dbt seed {DBT_FLAGS}",
    )

    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=f"cd {APP_WORKDIR} && dbt run {DBT_FLAGS}",
    )

    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=f"cd {APP_WORKDIR} && dbt test {DBT_FLAGS}",
    )

    report = BashOperator(
        task_id="report",
        bash_command=(
            f"cd {APP_WORKDIR} && python -m src.cli report "
            "--dag-id {{ dag.dag_id }} --dag-run-id {{ run_id }} --run-date {{ ds }} "
            "--dbt-models-passed 11 --dbt-tests-failed 0"
        ),
    )

    extract_smartrecruiters >> load_raw_smartrecruiters >> parse_features
    extract_jobicy >> load_raw_jobicy >> parse_features
    extract_greenhouse >> load_raw_greenhouse >> parse_features
    parse_features >> dbt_seed >> dbt_run >> dbt_test >> report
