"""Load daily files into the warehouse. Safe to run again.

    python ingestion/load.py --date 2022-09-01
    python ingestion/load.py --all

A day is replaced in one transaction: either the whole day is in, or nothing
changed. Rows that break a rule go to raw.rejects with every reason.
"""
import argparse

import _path  # noqa: F401
from common import LANDING, connect

SCHEMA = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.transactions (
    txn_id VARCHAR NOT NULL, load_date VARCHAR NOT NULL, txn_ts TIMESTAMP NOT NULL,
    from_bank VARCHAR NOT NULL, from_account VARCHAR NOT NULL,
    to_bank VARCHAR NOT NULL, to_account VARCHAR NOT NULL,
    amount_received DECIMAL(20,6) NOT NULL, receiving_currency VARCHAR NOT NULL,
    amount_paid DECIMAL(20,6) NOT NULL, payment_currency VARCHAR NOT NULL,
    payment_format VARCHAR NOT NULL, is_laundering BOOLEAN NOT NULL);
CREATE TABLE IF NOT EXISTS raw.rejects (load_date VARCHAR, reason VARCHAR, raw_row VARCHAR);
CREATE TABLE IF NOT EXISTS raw.load_runs (
    load_date VARCHAR PRIMARY KEY, rows_in_file BIGINT, rows_loaded BIGINT, rows_rejected BIGINT, loaded_at TIMESTAMP);
"""

FIELDS = ("txn_ts, from_bank, from_account, to_bank, to_account, amount_received, "
          "receiving_currency, amount_paid, payment_currency, payment_format, is_laundering")

# The source has no transaction id. Two identical rows can both be real payments, so the id is a hash
# of the whole row plus its count among identical rows. The same file always gives the same ids.
STAGE = f"""
CREATE OR REPLACE TEMP TABLE stage AS
WITH numbered AS (
    SELECT {FIELDS}, concat_ws('|', {', '.join(f"coalesce({c.strip()}, '')" for c in FIELDS.split(','))}) AS raw_row
    FROM read_parquet(?)
)
SELECT *,
    md5(raw_row || '#' || row_number() OVER (PARTITION BY raw_row)) AS txn_id,
    concat_ws('; ',
        CASE WHEN try_strptime(txn_ts, '%Y/%m/%d %H:%M') IS NULL THEN 'time is not readable' END,
        CASE WHEN coalesce(trim(from_bank), '') = '' OR coalesce(trim(from_account), '') = '' THEN 'sender is missing' END,
        CASE WHEN coalesce(trim(to_bank), '') = '' OR coalesce(trim(to_account), '') = '' THEN 'receiver is missing' END,
        CASE WHEN coalesce(try_cast(amount_paid AS DECIMAL(20,6)), 0) <= 0 THEN 'amount paid is not above zero' END,
        CASE WHEN coalesce(try_cast(amount_received AS DECIMAL(20,6)), 0) <= 0 THEN 'amount received is not above zero' END,
        CASE WHEN coalesce(trim(payment_currency), '') = '' OR coalesce(trim(receiving_currency), '') = '' THEN 'currency is missing' END,
        CASE WHEN coalesce(trim(payment_format), '') = '' THEN 'payment format is missing' END,
        CASE WHEN coalesce(is_laundering, '') NOT IN ('0', '1') THEN 'label is not 0 or 1' END
    ) AS reason
FROM numbered
"""


def load_day(con, day, landing=LANDING):
    folder = landing / f"date={day}"
    if not folder.exists():
        raise SystemExit(f"No file for {day} in {landing}")
    con.execute(SCHEMA)
    con.execute("BEGIN")
    try:
        con.execute(STAGE, [str(folder / "*.parquet")])
        for table in ("transactions", "rejects", "load_runs"):
            con.execute(f"DELETE FROM raw.{table} WHERE load_date = ?", [day])
        con.execute("""
            INSERT INTO raw.transactions
            SELECT txn_id, ?, strptime(txn_ts, '%Y/%m/%d %H:%M'), trim(from_bank), trim(from_account), trim(to_bank),
                trim(to_account), amount_received, trim(receiving_currency), amount_paid, trim(payment_currency),
                trim(payment_format), is_laundering = '1'
            FROM stage WHERE reason = ''""", [day])
        con.execute("INSERT INTO raw.rejects SELECT ?, reason, raw_row FROM stage WHERE reason <> ''", [day])
        con.execute("""
            INSERT INTO raw.load_runs
            SELECT ?, count(*), count(*) FILTER (reason = ''), count(*) FILTER (reason <> ''), current_localtimestamp()
            FROM stage""", [day])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return con.execute("SELECT rows_in_file, rows_loaded, rows_rejected FROM raw.load_runs WHERE load_date = ?", [day]).fetchone()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    pick = ap.add_mutually_exclusive_group(required=True)
    pick.add_argument("--date", help="one day, as YYYY-MM-DD")
    pick.add_argument("--all", action="store_true", help="every daily file")
    args = ap.parse_args()
    days = sorted(p.name.removeprefix("date=") for p in LANDING.glob("date=*")) if args.all else [args.date]
    with connect() as con:
        for d in days:
            rows, loaded, rejected = load_day(con, d)
            print(f"{d}: {rows:,} rows, {loaded:,} loaded, {rejected:,} rejected")
