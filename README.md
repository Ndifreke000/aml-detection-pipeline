# AML Detection Pipeline: finding money laundering in 5 million payments

A data pipeline that loads bank payments day by day, checks them, builds a warehouse, and points to the payments that look like money laundering, with reasons a person can check.

**All the data is synthetic.** It comes from IBM's public simulator, so no real person or bank is in it.

![Ten payments that pass through ten accounts and end where they began](docs/results/cycle.png)

## Results

Measured on days the model and the rules had not been tuned on. The [results page](docs/results/README.md) has every number, written by the code itself.

| | Result |
|---|---|
| Top 100 model alerts that are laundering | **99** (a simple "largest first" rule: 0) |
| Top 500 | **366** (simple rule: 9) |
| PR-AUC, where guessing gives 0.001 | **0.484** |
| Cycle, fan-out and scatter-gather alerts that are right | **62 of 62** |
| Fan-in alerts that are right | 31 of 170 |

At its chosen threshold the model still misses 54% of the laundering, and 46% of its alerts are wrong. The rules find some patterns well and others hardly at all.

## How it works

```
CSV ─▶ one file per day ─▶ loader ─▶ DuckDB warehouse, built and tested by dbt
                             │                   │
                       bad rows kept,      ┌─────┴──────┐
                       with a reason   pattern rules   XGBoost model
                                           └─────┬──────┘
                                    ranked alerts with reasons
```

| Step | Code | What it does |
|---|---|---|
| Load | [`ingestion/`](ingestion) | Replaces one day at a time, so running it twice changes nothing. Bad rows are set aside with every reason. |
| Model the data | [`dbt/`](dbt) | A star schema, plus features that only look at the four days before each payment. |
| Test the data | [`dbt/tests/`](dbt/tests) | Rows and money must match the source. The laundering label must not leak into the features. If a test fails, nothing after it runs. |
| Find patterns | [`detection/`](detection) | Fan-in, fan-out, cycles and scatter-gather, written as rules. |
| Rank payments | [`ml/`](ml) | Learns from the first days, is tuned on the next, and is tested once on the last. SHAP values give the reasons. |
| Report | [`docs/make_report.py`](docs/make_report.py) | Writes the results page and its charts. |

## Run it

You need Python 3.12 and about 3 GB of free disk space. The download is 476 MB.

```bash
git clone https://github.com/Ndifreke000/aml-detection-pipeline.git
cd aml-detection-pipeline
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
bash ingestion/download.sh
python run_all.py data/raw/HI-Small_Trans.csv --patterns data/raw/HI-Small_Patterns.txt
```

On a GitHub Actions machine the last command takes about two and a half minutes. To try it on a small invented file:

```bash
export AML_DATA=ci-data AML_REPORTS=ci-data/results
python tests/make_sample.py ci-data/raw/sample.csv
python run_all.py ci-data/raw/sample.csv
python -m pytest -q
```

GitHub runs that small version on every push. The full version is the "full run" workflow, started by hand.

## Three things I had to get right

- **The last days are a trap.** After 10 September ordinary payments stop but laundering goes on. A model tested there would look brilliant for the wrong reason, so those days are left out.
- **Money does not only shrink as it moves.** I expected each step of a cycle to lose a little. Exchange rates also push amounts up, and my first version found one cycle. Allowing for that, it finds 16.
- **Busy accounts look guilty.** A shop also receives money from many people. Fan-in alerts now need larger payments, and even so most of them are wrong.

## Limits

- A simulator made this data. Real launderers do not follow a script, so expect worse results on real payments.
- ACH transfers carry 87% of the laundering here. That is a quirk of the simulator. The rules look only at ACH, and payment type is what the model relies on most.
- The rules hardly ever find the stack, bipartite and random patterns.
- An alert is a reason for a person to look. It is never proof.

## Built, and not built

| Part | Status |
|---|---|
| Loader, warehouse, data tests, rules, model, report, GitHub checks | Built and running |
| [Airflow schedule](airflow/dags/aml_daily.py) for daily runs | Written, not yet run in Airflow |
| Google BigQuery, Cloud Storage and Terraform | Not built. DuckDB does the job on one machine. |
| Neo4j graph database | Not built. The patterns are found in Python and SQL. |

## Data and licence

[IBM Transactions for Anti-Money Laundering](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml), HI-Small file, under CDLA-Sharing-1.0. The raw file is not in this repo. The code is under the [MIT licence](LICENSE).

Made by [Ndifreke Ekanem](https://ndifrekeekanem.github.io) · [LinkedIn](https://www.linkedin.com/in/ndifreke-ekanem3101)
