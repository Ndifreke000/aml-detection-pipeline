"""Train a model that ranks payments by laundering risk, and test it on later days.

    python ml/train.py

The split is by time: learn from the first days, tune on the next ones, and test
once on the last ones. A random split would let the model see the future.
"""
import json

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import average_precision_score, precision_recall_curve

import _path  # noqa: F401
from common import DATA, REPORTS, connect, normal_days, split_days

NOT_FEATURES = ["txn_id", "txn_ts", "txn_date", "sender_id", "receiver_id", "is_laundering"]
CATEGORIES = ["payment_format", "payment_currency"]


def load(con, days):
    df = con.execute("""
        SELECT f.*, l.is_laundering FROM features.ftr_transactions f JOIN staging.stg_labels l USING (txn_id)
        WHERE f.txn_date BETWEEN ? AND ? ORDER BY f.txn_id""", [days[0], days[-1]]).df()
    for c in df.columns:
        if df[c].dtype == "float64":
            df[c] = df[c].astype("float32")
        elif df[c].dtype == "int64":
            df[c] = df[c].astype("int32")
    return df


def top(y, score, k):
    k = min(k, len(y))
    order = np.argsort(-score, kind="stable")[:k]
    return {"alerts": k, "right": int(y[order].sum()), "precision": float(y[order].mean()), "recall": float(y[order].sum() / y.sum())}


def main():
    with connect(read_only=True) as con:
        days, left_out = normal_days(con)
        parts = split_days(days)
        levels = {c: [r[0] for r in con.execute(f"SELECT DISTINCT {c} FROM features.ftr_transactions ORDER BY 1").fetchall()] for c in CATEGORIES}
        frames = {name: load(con, d) for name, d in parts.items()}
        detail = con.execute("SELECT count(*), count(*) FILTER (is_laundering) FROM staging.stg_labels WHERE txn_date IN (SELECT unnest(?))", [left_out]).fetchone() if left_out else (0, 0)
    features = [c for c in frames["train"].columns if c not in NOT_FEATURES]
    X, y = {}, {}
    for name, df in frames.items():
        for c in CATEGORIES:
            df[c] = pd.Categorical(df[c], categories=levels[c])
        X[name], y[name] = df[features], df["is_laundering"].to_numpy().astype(int)

    model = xgb.XGBClassifier(
        n_estimators=600, learning_rate=0.08, max_depth=7, min_child_weight=5, subsample=0.8, colsample_bytree=0.8,
        tree_method="hist", enable_categorical=True, eval_metric="aucpr", early_stopping_rounds=50, random_state=7, n_jobs=6)
    model.fit(X["train"], y["train"], eval_set=[(X["tune"], y["tune"])], verbose=False)
    score = {n: model.predict_proba(X[n])[:, 1] for n in ("tune", "test")}

    # Choose the alert threshold on the tuning days, then use it unchanged on the test days.
    p, r, t = precision_recall_curve(y["tune"], score["tune"])
    f1 = 2 * p * r / np.maximum(p + r, 1e-9)
    threshold = float(t[min(int(f1.argmax()), len(t) - 1)])
    flagged = score["test"] >= threshold
    right = int(y["test"][flagged].sum())
    precision, recall = right / max(int(flagged.sum()), 1), right / max(int(y["test"].sum()), 1)

    # A simple rule to beat: flag the largest payments of the format that carried most laundering in training.
    tr = frames["train"]
    fmt = tr[tr["is_laundering"]].payment_format.value_counts().index[0]
    rule = (frames["test"].payment_format == fmt).to_numpy() * frames["test"].amount_usd.to_numpy()

    booster = model.get_booster()
    order = np.argsort(-score["test"], kind="stable")
    sample = xgb.DMatrix(X["test"].iloc[order[:2000]], enable_categorical=True)
    why = booster.predict(sample, pred_contribs=True, iteration_range=(0, model.best_iteration + 1))[:, :-1]  # SHAP values
    names = np.array(features)
    importance = sorted(zip(names.tolist(), np.abs(why).mean(axis=0).tolist(), strict=True), key=lambda x: -x[1])

    alerts = frames["test"].iloc[order[:1000]][["txn_id", "txn_ts", "sender_id", "receiver_id", "amount_usd", "payment_format", "is_laundering"]].copy()
    alerts.insert(0, "rank", range(1, len(alerts) + 1))
    alerts["score"] = score["test"][order[:1000]].round(5)
    alerts["reasons"] = ["; ".join(names[np.argsort(-w)[:3]]) for w in why[:1000]]
    REPORTS.mkdir(parents=True, exist_ok=True)
    alerts.to_csv(REPORTS / "top_alerts.csv", index=False)

    pc, rc, _ = precision_recall_curve(y["test"], score["test"])
    keep = np.unique(np.linspace(0, len(pc) - 1, 400).astype(int))
    result = {
        "days": {k: [str(v[0]), str(v[-1])] for k, v in parts.items()},
        "days_left_out": {"days": len(left_out), "payments": detail[0], "laundering": detail[1]},
        "rows": {k: len(v) for k, v in y.items()}, "laundering": {k: int(v.sum()) for k, v in y.items()},
        "pr_auc": {"model": float(average_precision_score(y["test"], score["test"])),
                   "rule": float(average_precision_score(y["test"], rule)), "guessing": float(y["test"].mean())},
        "rule": f"largest {fmt} payments first",
        "top": {str(k): {"model": top(y["test"], score["test"], k), "rule": top(y["test"], rule, k)} for k in (100, 500, 1000)},
        "at_threshold": {"threshold": threshold, "alerts": int(flagged.sum()), "precision": precision, "recall": recall,
                         "f1": 2 * precision * recall / max(precision + recall, 1e-9)},
        "importance": importance[:12], "trees": int(model.best_iteration + 1), "curve": [pc[keep].round(4).tolist(), rc[keep].round(4).tolist()],
    }
    (REPORTS / "model.json").write_text(json.dumps(result, indent=1))
    model.save_model(DATA / "model.json")
    print(f"Test days {result['days']['test']}: PR-AUC {result['pr_auc']['model']:.3f} "
          f"(rule {result['pr_auc']['rule']:.3f}, guessing {result['pr_auc']['guessing']:.4f})")
    print(f"Top 100 alerts: {result['top']['100']['model']['right']} are laundering")


if __name__ == "__main__":
    main()
