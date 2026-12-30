"""Write a small invented data set in the same format as the IBM file.

    python tests/make_sample.py data/raw/sample.csv

About 12,000 ordinary payments, plus fan-in, fan-out, cycle and scatter-gather
schemes that we planted, so the detectors have known answers to find.
"""
import csv
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

START = datetime(2022, 9, 1)
HEADER = ["Timestamp", "From Bank", "Account", "To Bank", "Account", "Amount Received", "Receiving Currency",
          "Amount Paid", "Payment Currency", "Payment Format", "Is Laundering"]
FORMATS = ["Cheque", "Credit Card", "ACH", "Cash", "Wire"]


def build(seed=7, normal=12000, accounts=1500, days=10):
    rnd = random.Random(seed)
    acct = [(f"{rnd.randint(1, 60):03d}", f"80{i:06X}0") for i in range(accounts)]
    rows, schemes = [], []

    def pay(when, a, b, amount, fmt, label):
        cur, rate = rnd.choice([("US Dollar", 1.0)] * 4 + [("Euro", 0.85)])
        value = f"{amount * rate:.2f}"
        rows.append([when.strftime("%Y/%m/%d %H:%M"), *a, *b, value, cur, value, cur, fmt, label])

    def later(when, hours):
        return when + timedelta(minutes=rnd.randint(5, int(hours * 60)))

    for _ in range(normal):
        a, b = rnd.sample(acct, 2)
        pay(START + timedelta(minutes=rnd.randrange(days * 1440)), a, b, rnd.lognormvariate(6, 1.5) + 1, rnd.choice(FORMATS), 0)
    for a in rnd.sample(acct, 40):  # exchanges give the pipeline its exchange rates
        when, usd = START + timedelta(minutes=rnd.randrange(days * 1440)), rnd.uniform(100, 5000)
        rows.append([when.strftime("%Y/%m/%d %H:%M"), *a, *a, f"{usd:.2f}", "US Dollar", f"{usd * .85:.2f}", "Euro", "ACH", 0])

    for k in range(24):
        kind = ["fan_out", "fan_in", "cycle", "scatter_gather"][k % 4]
        when = START + timedelta(hours=rnd.uniform(0, (days - 4) * 24))
        people = rnd.sample(acct, 12)
        amount, first = rnd.uniform(5000, 15000), len(rows)
        if kind == "fan_out":
            for b in people[1:]:
                pay(later(when, 60), people[0], b, amount * rnd.uniform(.8, 1.2), "ACH", 1)
        elif kind == "fan_in":
            for a in people[1:]:
                pay(later(when, 60), a, people[0], amount * rnd.uniform(.8, 1.2), "ACH", 1)
        elif kind == "cycle":
            ring = people[:rnd.randint(4, 7)]
            for a, b in zip(ring, ring[1:] + ring[:1], strict=True):
                when, amount = later(when, 10), amount * rnd.uniform(.93, .99)
                pay(when, a, b, amount, "ACH", 1)
        else:
            for m in people[2:9]:
                t = later(when, 30)
                pay(t, people[0], m, amount, "ACH", 1)
                pay(later(t, 30), m, people[1], amount * rnd.uniform(.93, .99), "ACH", 1)
        schemes.append((kind, len(rows) - first))
    rows.sort(key=lambda r: r[0])
    return rows, schemes


def write(path, **kw):
    rows, schemes = build(**kw)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(HEADER)
        out.writerows(rows)
    return rows, schemes


if __name__ == "__main__":
    made, planted = write(sys.argv[1])
    print(f"{len(made):,} invented payments, {len(planted)} planted schemes")
