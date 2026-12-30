"""Run the whole pipeline, from the CSV to the results page.

    python run_all.py data/raw/HI-Small_Trans.csv --patterns data/raw/HI-Small_Patterns.txt

Each step is a normal script, so any of them can also be run alone.
"""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

from common import ROOT, WAREHOUSE

BIN = Path(sys.executable).parent


def step(name, *cmd, cwd=ROOT):
    print(f"\n== {name}", flush=True)
    start = time.time()
    env = {**os.environ, "AML_WAREHOUSE": str(WAREHOUSE.resolve()), "DBT_PROFILES_DIR": str(ROOT / "dbt"),
           "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    if subprocess.run([str(c) for c in cmd], cwd=cwd, env=env).returncode:
        sys.exit(f"Stopped: {name} failed, so nothing after it ran.")
    print(f"   {time.time() - start:.0f}s", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("csv")
    ap.add_argument("--patterns", help="IBM's list of laundering attempts, used only to score the detectors")
    args = ap.parse_args()
    py = sys.executable
    step("Split into daily files", py, "ingestion/split_days.py", args.csv)
    step("Load every day", py, "ingestion/load.py", "--all")
    step("Build and test the warehouse", BIN / "dbt", "build", "--quiet", cwd=ROOT / "dbt")
    step("Detect patterns", py, "detection/run.py", *(["--patterns", args.patterns] if args.patterns else []))
    step("Train and test the model", py, "ml/train.py")
    step("Write the results", py, "docs/make_report.py")
