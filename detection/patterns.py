"""Rules that look for known money laundering shapes. None of them reads the label.

fan_out         one account pays many new partners within a few days
fan_in          many new partners pay one account within a few days
scatter_gather  one account reaches another through several middle accounts
cycle           money goes round and comes back, losing a little at each step

Each rule returns alerts: (typology, account, score, [txn_id, ...]).
"""
from collections import defaultdict

DEFAULTS = {
    "window_days": 4,        # how long one scheme may take
    "min_partners": 6,       # new partners needed for a fan
    "min_usd_fan_out": 0,
    "min_usd_fan_in": 5000,  # shops and employers also collect from many people, but in smaller payments
    "min_middle": 3,         # middle accounts needed for scatter-gather
    "keep_low": 0.80,        # money passed on, as a share of money received
    "keep_high": 1.25,
    "mid_low": 0.5,          # the same for middle accounts, looser because they split and mix
    "mid_high": 1.3,
    "min_usd": 1000,         # ignore small payments when following money
    "max_hops": 10,
    "min_hops": 3,
    "max_degree": 60,        # accounts busier than this look like businesses, not mules
    "formats": ("ACH",),
    "until": "9999-01-01",   # ignore payments from this time on
}


def candidates(con, cfg):
    """Payments in the formats we follow, kept as a small table.

    is_new marks the first payment between two accounts. The fan rules count only those. The rules that
    follow money use every payment, because launderers also reuse accounts that have paid each other before.
    """
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE cand AS
        SELECT e.txn_id, e.txn_ts AS ts, t.sender_id AS a, t.receiver_id AS b, t.amount_usd AS usd, e.is_new_pair AS is_new
        FROM features.ftr_account_events e JOIN marts.fct_transactions t USING (txn_id)
        WHERE e.direction = 'out' AND t.txn_ts < CAST(? AS TIMESTAMP)
          AND t.payment_format IN ({', '.join(f"'{f}'" for f in cfg['formats'])})""", [cfg['until']])


def fans(con, cfg):
    found = []
    for name, hub in (("fan_out", "a"), ("fan_in", "b")):
        rows = con.execute(f"""
            WITH w AS (
                SELECT {hub} AS hub, ts, count(*) OVER (PARTITION BY {hub} ORDER BY ts
                    RANGE BETWEEN INTERVAL {cfg['window_days']} DAY PRECEDING AND CURRENT ROW) AS n
                FROM cand WHERE is_new),
            peak AS (SELECT hub, arg_max(ts, n) AS ts, max(n) AS n FROM w GROUP BY hub HAVING max(n) >= {cfg['min_partners']})
            SELECT p.hub, p.n, list(c.txn_id ORDER BY c.ts, c.txn_id)
            FROM peak p JOIN cand c ON c.is_new AND c.{hub} = p.hub AND c.ts BETWEEN p.ts - INTERVAL {cfg['window_days']} DAY AND p.ts
            GROUP BY ALL HAVING median(c.usd) >= {cfg['min_usd_' + name]}""").fetchall()
        found += [(name, h, float(n), ids) for h, n, ids in rows]
    return found


def scatter_gather(con, cfg):
    rows = con.execute(f"""
        WITH quiet AS (
            SELECT account_id FROM marts.dim_account WHERE payments_sent + payments_received <= {cfg['max_degree']}),
        legs AS (
            SELECT x.a, y.b AS z, x.b AS mid, x.txn_id AS t1, y.txn_id AS t2, x.ts
            FROM cand x JOIN cand y ON y.a = x.b AND y.ts > x.ts AND y.ts <= x.ts + INTERVAL {cfg['window_days']} DAY
            JOIN quiet q ON q.account_id = x.b
            WHERE x.a <> y.b AND y.usd BETWEEN {cfg['mid_low']} * x.usd AND {cfg['mid_high']} * x.usd)
        SELECT a || ' to ' || z, count(DISTINCT mid), list(DISTINCT t1) || list(DISTINCT t2)
        FROM legs GROUP BY a, z HAVING count(DISTINCT mid) >= {cfg['min_middle']}""").fetchall()
    return [("scatter_gather", k, float(n), sorted(ids)) for k, n, ids in rows]


def cycles(con, cfg):
    """Follow each payment forward while the next account passes on almost the same amount."""
    links = con.execute(f"""
        SELECT x.txn_id, y.txn_id
        FROM cand x JOIN cand y ON y.a = x.b AND y.ts > x.ts AND y.ts <= x.ts + INTERVAL {cfg['window_days'] / 2:.0f} DAY
            AND y.usd BETWEEN {cfg['keep_low']} * x.usd AND {cfg['keep_high']} * x.usd
        WHERE x.usd >= {cfg['min_usd']}""").fetchall()
    ends = dict((t, (a, b)) for t, a, b in con.execute("SELECT txn_id, a, b FROM cand").fetchall()) if links else {}
    after = defaultdict(list)
    for x, y in links:
        after[x].append(y)
    found, used = [], set()
    for start in sorted(after):
        home, stack = ends[start][0], [(start,)]
        steps = 0
        while stack and steps < 20000:
            path = stack.pop()
            steps += 1
            for nxt in after.get(path[-1], ()):
                to = ends[nxt][1]
                if to == home and len(path) + 1 >= cfg["min_hops"]:
                    ids = (*path, nxt)
                    if not used & set(ids):
                        used |= set(ids)
                        found.append(("cycle", home, float(len(ids)), list(ids)))
                    stack = []
                    break
                if len(path) + 1 < cfg["max_hops"] and to not in {ends[p][0] for p in path}:
                    stack.append((*path, nxt))
    return found


def detect(con, **overrides):
    cfg = {**DEFAULTS, **overrides}
    candidates(con, cfg)
    return fans(con, cfg) + scatter_gather(con, cfg) + cycles(con, cfg)
