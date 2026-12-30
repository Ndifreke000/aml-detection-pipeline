"""Run the detectors, save the alerts, then score them against the answer key.

    python detection/run.py --patterns data/raw/HI-Small_Patterns.txt

The alerts are saved before any label is read.
"""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import timedelta

import pandas as pd

import _path  # noqa: F401
from common import REPORTS, connect, normal_days, split_days
from patterns import detect


def save(con, alerts):
    df = pd.DataFrame(
        [(hashlib.md5("|".join(sorted(ids)).encode()).hexdigest()[:12], kind, who, score, len(ids), sorted(ids)) for kind, who, score, ids in alerts],
        columns=["alert_id", "typology", "account", "score", "payments", "txn_ids"]).drop_duplicates(["alert_id", "typology"])
    con.execute("BEGIN")
    con.execute("CREATE SCHEMA IF NOT EXISTS alerts")
    con.execute("CREATE OR REPLACE TABLE alerts.pattern_alerts (alert_id VARCHAR, typology VARCHAR, account VARCHAR, score DOUBLE, payments BIGINT, txn_ids VARCHAR[])")
    if len(df):
        con.execute("INSERT INTO alerts.pattern_alerts SELECT * FROM df")
    con.execute("COMMIT")
    return df


def read_patterns(path):
    """IBM's list of laundering attempts: [(type, [row text, ...]), ...]."""
    attempts, rows, kind = [], None, None
    for line in open(path):
        line = line.strip()
        if line.startswith("BEGIN LAUNDERING ATTEMPT"):
            kind, rows = line.split(" - ", 1)[1].split(":")[0].strip().lower().replace("-", "_"), []
        elif line.startswith("END LAUNDERING ATTEMPT"):
            attempts.append((kind, rows))
            rows = None
        elif line and rows is not None:
            rows.append(line)
    return attempts


def score(con, df, patterns=None, since=None):
    """An alert is right when at least half of its payments are laundering.

    since: score only the alerts that end on or after this day.
    """
    if since and len(df):
        con.register("alerts_df", df[["alert_id", "typology", "txn_ids"]])
        late = con.execute("""
            SELECT alert_id || typology FROM (SELECT alert_id, typology, unnest(txn_ids) AS txn_id FROM alerts_df)
            JOIN marts.fct_transactions USING (txn_id) GROUP BY ALL HAVING max(txn_date) >= ?""", [since]).fetchall()
        df = df[(df.alert_id + df.typology).isin([r[0] for r in late])]
    dirty = {r[0] for r in con.execute("SELECT txn_id FROM staging.stg_labels WHERE is_laundering").fetchall()}
    out = {"laundering_payments": len(dirty), "by_typology": {}}
    caught = set()
    for kind, g in df.groupby("typology"):
        share = [sum(t in dirty for t in ids) / len(ids) for ids in g.txn_ids]
        hits = {t for ids in g.txn_ids for t in ids} & dirty
        caught |= hits
        out["by_typology"][kind] = {"alerts": len(g), "right": sum(s >= 0.5 for s in share),
                                    "payments_flagged": int(g.payments.sum()), "laundering_caught": len(hits)}
    out["laundering_caught"] = len(caught)
    if patterns:
        flagged = {t for ids in df.txn_ids for t in ids}
        text = defaultdict(list)
        for i, raw in con.execute("""
            SELECT txn_id, concat_ws('|', strftime(txn_ts, '%Y/%m/%d %H:%M'), from_account, to_account, payment_format,
                cast(amount_paid AS DECIMAL(20,2)))
            FROM raw.transactions WHERE is_laundering""").fetchall():
            text[raw].append(i)
        total, found = Counter(), Counter()
        for kind, rows in read_patterns(patterns):
            ids = []
            for r in rows:
                f = r.split(",")
                ids += text.get("|".join([f[0], f[2], f[4], f[9], f"{float(f[7]):.2f}"]), [])[:1]
            total[kind] += 1
            found[kind] += bool(ids) and sum(i in flagged for i in ids) >= len(rows) / 2
        out["ibm_attempts"] = {k: {"attempts": total[k], "found": found[k]} for k in sorted(total)}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--patterns")
    args = ap.parse_args()
    with connect() as con:
        days, _ = normal_days(con)
        # The rules were tuned on the training days, so the days after them are the fair test.
        since = split_days(days)["tune"][0]
        table = save(con, detect(con, until=str(days[-1] + timedelta(days=1))))
        result = {**score(con, table, args.patterns), "unseen_from": str(since), "unseen": score(con, table, since=since)["by_typology"]}
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "detectors.json").write_text(json.dumps(result, indent=1))
    for k, v in result["by_typology"].items():
        u = result["unseen"].get(k, {"alerts": 0, "right": 0})
        print(f"{k}: {v['alerts']:,} alerts, {v['right']:,} right. From {since}: {u['alerts']:,} alerts, {u['right']:,} right")
    for k, v in result.get("ibm_attempts", {}).items():
        print(f"IBM {k}: found {v['found']} of {v['attempts']}")
