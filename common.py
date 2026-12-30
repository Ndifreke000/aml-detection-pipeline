"""Paths and the database connection, shared by every step."""
import os
from pathlib import Path
from statistics import median

import duckdb

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("AML_DATA", ROOT / "data"))
WAREHOUSE = Path(os.environ.get("AML_WAREHOUSE", DATA / "warehouse.duckdb"))
LANDING = DATA / "landing"
REPORTS = Path(os.environ.get("AML_REPORTS", ROOT / "docs" / "results"))


def connect(read_only=False):
    """Open the warehouse. Big sorts spill to disk instead of filling the memory."""
    WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(WAREHOUSE), read_only=read_only)
    con.execute(f"SET memory_limit='{os.environ.get('AML_MEMORY', '4GB')}'")
    con.execute(f"SET temp_directory='{DATA / 'tmp'}'")
    con.execute("SET preserve_insertion_order=false")
    return con


def normal_days(con):
    """Days with ordinary traffic.

    IBM's file stops ordinary payments after ten days but lets unfinished laundering run on, so the
    last days are almost all laundering. Any model looks brilliant there. We leave those days out.
    """
    days = con.execute("SELECT date_day, payments FROM marts.dim_date ORDER BY 1").fetchall()
    usual = median(sorted((n for _, n in days), reverse=True)[:7])
    return [d for d, n in days if n >= 0.1 * usual], [d for d, n in days if n < 0.1 * usual]


def split_days(days):
    """First 60% of days to learn from, next 20% to tune on, last 20% to test once."""
    a, b = round(len(days) * 0.6), round(len(days) * 0.8)
    return {"train": days[:a], "tune": days[a:b], "test": days[b:]}
