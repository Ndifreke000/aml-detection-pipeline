"""Daily run: load one day, rebuild and test the warehouse, then detect and score.

Loading a day replaces that day, so a retry or a backfill is always safe.
If a data test fails, the tasks after it do not run and yesterday's alerts stay in place.
"""
import os
from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

HOME = os.environ.get("AML_HOME", "/opt/aml")
PY = os.environ.get("AML_PYTHON", f"{HOME}/.venv/bin/python")

with DAG(
    dag_id="aml_daily",
    description="Load, test and score one day of payments",
    schedule="0 5 * * *",
    start_date=datetime(2022, 9, 1),
    end_date=datetime(2022, 9, 10),
    catchup=True,
    max_active_runs=1,  # DuckDB allows one writer at a time
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["aml"],
) as dag:
    load = BashOperator(
        task_id="load_day", bash_command=f"cd {HOME} && {PY} ingestion/load.py --date {{{{ ds }}}}")
    build = BashOperator(
        task_id="build_and_test_warehouse",
        bash_command=f"cd {HOME}/dbt && DBT_PROFILES_DIR=. {os.path.dirname(PY)}/dbt build")
    detect = BashOperator(task_id="detect_patterns", bash_command=f"cd {HOME} && {PY} detection/run.py")

    load >> build >> detect
