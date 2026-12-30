"""Write docs/results/README.md and its charts from the numbers the other steps saved."""
import json
import sys
from pathlib import Path

import matplotlib

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402

from common import REPORTS, connect  # noqa: E402

INK, BLUE, ORANGE, GREY = "#0f1220", "#1f2f86", "#d9441a", "#8b90a3"
NAMES = {"fan_out": "Fan-out", "fan_in": "Fan-in", "cycle": "Cycle", "scatter_gather": "Scatter-gather"}


def curve(m):
    fig, ax = plt.subplots(figsize=(7, 4.2))
    p, r = m["curve"]
    ax.plot(r, p, color=BLUE, lw=2)
    ax.axhline(m["pr_auc"]["guessing"], color=GREY, lw=1.5, ls="--")
    ax.text(0.99, m["pr_auc"]["guessing"] + 0.02, "guessing", color=INK, ha="right")
    t = m["at_threshold"]
    ax.plot(t["recall"], t["precision"], "o", color=ORANGE, ms=9)
    ax.annotate("chosen threshold", (t["recall"], t["precision"]), xytext=(10, 8), textcoords="offset points", color=INK)
    ax.set(xlabel="Share of laundering caught", ylabel="Share of alerts that are right", xlim=(0, 1), ylim=(0, 1.02))
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title("The model on days it never saw", loc="left", color=INK, weight="bold")
    fig.tight_layout()
    fig.savefig(REPORTS / "precision_recall.png", dpi=150)
    plt.close(fig)


def biggest_cycle(con):
    row = con.execute("SELECT account, txn_ids FROM alerts.pattern_alerts WHERE typology = 'cycle' ORDER BY payments DESC, alert_id LIMIT 1").fetchone()
    if not row:
        return []
    steps = con.execute("""
        SELECT t.txn_ts, t.sender_id, t.receiver_id, t.amount_paid, t.payment_currency, t.amount_usd, l.is_laundering
        FROM marts.fct_transactions t JOIN staging.stg_labels l USING (txn_id) WHERE list_contains(?, t.txn_id) ORDER BY t.txn_ts""", [row[1]]).fetchall()
    g = nx.DiGraph()
    for s in steps:
        g.add_edge(s[1], s[2], usd=f"${s[5]:,.0f}")
    pos = nx.circular_layout(g)
    fig, ax = plt.subplots(figsize=(7, 6))
    nx.draw_networkx_nodes(g, pos, ax=ax, node_color=[ORANGE if n == row[0] else BLUE for n in g], node_size=520)
    nx.draw_networkx_edges(g, pos, ax=ax, edge_color=INK, width=1.8, arrowsize=18, node_size=560)
    nx.draw_networkx_edge_labels(g, pos, nx.get_edge_attributes(g, "usd"), ax=ax, font_size=9, font_color=INK)
    nx.draw_networkx_labels(g, pos, {n: str(i + 1) for i, n in enumerate(g)}, ax=ax, font_color="white", font_weight="bold")
    ax.set_title("Money that came home: the longest cycle found", loc="left", color=INK, weight="bold")
    ax.axis("off")
    ax.margins(0.12)
    fig.tight_layout()
    fig.savefig(REPORTS / "cycle.png", dpi=150)
    plt.close(fig)
    return steps


def main():
    d, m = (json.loads((REPORTS / f).read_text()) for f in ("detectors.json", "model.json"))
    with connect(read_only=True) as con:
        rows, accounts = con.execute("SELECT (SELECT count(*) FROM marts.fct_transactions), (SELECT count(*) FROM marts.dim_account)").fetchone()
        steps = biggest_cycle(con)
    curve(m)
    t, a, top = m["pr_auc"], m["at_threshold"], m["top"]
    out = [
        "# Results", "",
        f"All data is **synthetic**. {rows:,} payments between {accounts:,} accounts, of which {d['laundering_payments']:,} are laundering.", "",
        "## The model", "",
        f"It learned from {m['days']['train'][0]} to {m['days']['train'][1]}, was tuned on {m['days']['tune'][0]} to {m['days']['tune'][1]}, "
        f"and was tested once on {m['days']['test'][0]} to {m['days']['test'][1]}: {m['rows']['test']:,} payments, {m['laundering']['test']:,} of them laundering.", "",
        "| | Model | Simple rule | Guessing |", "|---|---|---|---|",
        f"| PR-AUC (1 is perfect) | **{t['model']:.3f}** | {t['rule']:.3f} | {t['guessing']:.4f} |",
        *[f"| Right in the top {k} alerts | **{v['model']['right']}** | {v['rule']['right']} | {t['guessing'] * v['model']['alerts']:.1f} |" for k, v in top.items()], "",
        f"The simple rule is: {m['rule']}.", "",
        f"At the threshold chosen on the tuning days, the model raises {a['alerts']:,} alerts. {a['precision']:.0%} are right, and they catch {a['recall']:.0%} of the laundering (F1 {a['f1']:.2f}).", "",
        "![Precision and recall](precision_recall.png)", "",
        "**What it relies on most**, from SHAP values on the 2,000 highest scores: " + ", ".join(f"`{n}`" for n, _ in m["importance"][:6]) + ".", "",
        "## The pattern rules", "",
        f"Tuned on the first days only. The fair test is the last column: alerts that end on or after {d['unseen_from']}. An alert is right when at least half of its payments are laundering.", "",
        "| Pattern | Alerts | Right | Alerts on unseen days | Right |", "|---|---|---|---|---|",
    ]
    for k, v in d["by_typology"].items():
        u = d["unseen"].get(k, {"alerts": 0, "right": 0})
        out.append(f"| {NAMES[k]} | {v['alerts']:,} | {v['right']:,} | {u['alerts']:,} | {u['right']:,} |")
    out += ["", f"Together the rules flag {d['laundering_caught']:,} of the {d['laundering_payments']:,} laundering payments ({d['laundering_caught'] / d['laundering_payments']:.0%})."]
    if "ibm_attempts" in d:
        out += ["", "IBM also lists each scheme it planted. A scheme counts as found when at least half of its payments were flagged.", "",
                "| Scheme in the data | Planted | Found |", "|---|---|---|",
                *[f"| {k.replace('_', '-').capitalize()} | {v['attempts']} | {v['found']} |" for k, v in d["ibm_attempts"].items()]]
    if steps:
        out += ["", "## One case, step by step", "", "The longest cycle the rules found.", "", "![A cycle of payments](cycle.png)", "",
                "| When | From | To | Paid | In US dollars | Laundering? |", "|---|---|---|---|---|---|",
                *[f"| {s[0]:%d %b %H:%M} | {s[1]} | {s[2]} | {s[3]:,.2f} {s[4]} | {s[5]:,.0f} | {'yes' if s[6] else 'no'} |" for s in steps]]
    left = m["days_left_out"]
    out += ["", "## Limits", "",
            "- The data is made by a simulator. Real launderers do not follow a script, so real results would be worse.",
            "- Most laundering here uses ACH, which is a quirk of the simulator. The rules look only at ACH, and the model leans on it too.",
            f"- {left['days']} days at the end were left out: {left['payments']:,} payments, {left['laundering']:,} of them laundering. Ordinary payments had stopped there, so any model would look brilliant.",
            "- An alert is a reason for a person to look, never proof.", ""]
    (REPORTS / "README.md").write_text("\n".join(out))
    print(f"Wrote {REPORTS / 'README.md'}")


if __name__ == "__main__":
    main()
