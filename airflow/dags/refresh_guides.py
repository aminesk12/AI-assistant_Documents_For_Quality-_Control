"""Every morning: load the official guides, examine the result, publish it only if it is good."""
import os
from datetime import datetime, timedelta, timezone

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

HOME = os.getenv("ASSISTANT_HOME", "/opt/assistant")


def step(name: str, command: str, **options) -> BashOperator:
    return BashOperator(task_id=name, bash_command=f"{HOME}/.venv/bin/python -m assistant.pipeline {command}",
                        cwd=HOME, append_env=True, **options)


with DAG(
    dag_id="refresh_guides",
    schedule="23 5 * * *",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,  # only today's guides exist
    max_active_runs=1,
    tags=["assistant"],
) as dag:
    # An interrupted load resumes where it stopped, so retrying it is cheap.
    # The exam is not retried: a bad version would only fail again.
    (step("build", "build", retries=2, retry_delay=timedelta(minutes=5), execution_timeout=timedelta(hours=2))
     >> step("evaluate_and_publish", "evaluate", execution_timeout=timedelta(hours=1)))
