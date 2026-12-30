"""Cut the one big CSV into one file per day, the way a bank would send it.

    python ingestion/split_days.py data/raw/HI-Small_Trans.csv

Every column stays text here. Checking the values is the loader's job, so a bad
row still arrives and can be explained. Rows without a readable date go to
date=invalid.
"""
import argparse
import shutil

import duckdb

import _path  # noqa: F401
from common import DATA, LANDING

COLUMNS = ["txn_ts", "from_bank", "from_account", "to_bank", "to_account", "amount_received",
           "receiving_currency", "amount_paid", "payment_currency", "payment_format", "is_laundering"]


def split(csv_path, landing=LANDING):
    # Build beside the real folder and swap at the end, so a crash cannot leave half a day.
    building = landing.with_name(landing.name + "_building")
    shutil.rmtree(building, ignore_errors=True)
    building.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET memory_limit='4GB'; SET temp_directory='{DATA / 'tmp'}'")
    names = "{" + ", ".join(f"'{c}': 'VARCHAR'" for c in COLUMNS) + "}"
    con.execute(f"""
        COPY (
            SELECT *, coalesce(strftime(try_strptime(txn_ts, '%Y/%m/%d %H:%M'), '%Y-%m-%d'), 'invalid') AS date
            FROM read_csv(?, header=true, columns={names}, null_padding=true, strict_mode=false)
        ) TO '{building}' (FORMAT parquet, PARTITION_BY (date), OVERWRITE_OR_IGNORE)
    """, [str(csv_path)])
    shutil.rmtree(landing, ignore_errors=True)
    building.rename(landing)
    return sorted(p.name.removeprefix("date=") for p in landing.glob("date=*"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("csv")
    days = split(ap.parse_args().csv)
    print(f"{len(days)} daily files, {days[0]} to {days[-1]}")
