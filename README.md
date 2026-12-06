# AML Intelligence Pipeline

An end-to-end data engineering and graph analytics system that detects money laundering patterns in bank transactions.

Transactions are loaded daily, modelled into a warehouse, tested for quality, turned into a transaction graph, and scored by rule-based detectors and a machine learning model. The output is a ranked table of suspicious account clusters an investigator can act on.

> 🚧 **Under active development.** Each component is built alongside a module in my [data-engineering-journey](https://github.com/Ndifreke000/data-engineering-journey) learning log.

## Architecture

```
Kaggle CSV ─▶ Python loader ─▶ Cloud Storage ─▶ BigQuery (raw)
                                                    │
                                              dbt models + tests
                                                    │
                                    star schema (facts and dimensions)
                                                    │
                                        Neo4j transaction graph
                                         │                  │
                              Cypher detectors      graph features + XGBoost
                                         └────────┬─────────┘
                                          alert table + SHAP explanations

Orchestrated by Airflow · infrastructure by Terraform · CI by GitHub Actions
```

## Build status

| Component | Folder | Status |
| --- | --- | --- |
| Ingestion: chunked Python loader, idempotent | `ingestion/` | ⬜ |
| Containerised local stack (Docker Compose) | root | ⬜ |
| Warehouse model: star schema in dbt, with tests | `dbt/` | ⬜ |
| Orchestration: daily Airflow DAG with backfills | `airflow/` | ⬜ |
| Cloud: BigQuery and Cloud Storage via Terraform | `infra/terraform/` | ⬜ |
| Data quality gate and CI | `quality/`, `.github/` | ⬜ |
| Transaction graph in Neo4j, PageRank and Louvain | `graph/` | ⬜ |
| Typology detectors: fan-in, fan-out, cycles, scatter-gather | `detection/` | ⬜ |
| Graph-feature model with SHAP explanations | `ml/` | ⬜ |
| End-to-end run, results and write-up | `docs/` | ⬜ |

## Dataset

[IBM Transactions for Anti-Money Laundering](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml), HI-Small file. It is fully synthetic, so no real person's data is involved, and laundering labels are complete, which makes detection measurable. Raw data is not committed.

## Results

_To be added as components are completed: detector precision and recall, model PR-AUC and precision at top 100 alerts, and one investigated laundering cluster._

## Run it (Linux)

_Setup steps will be added with the Docker Compose stack._

## Stack

Python · SQL · Docker · dbt · Apache Airflow · Google BigQuery · Cloud Storage · Terraform · Great Expectations / Soda · GitHub Actions · Neo4j (Cypher, Graph Data Science) · NetworkX · XGBoost · SHAP

## Author

**Ndifreke Ekanem** · [LinkedIn](https://www.linkedin.com/in/ndifreke-ekanem3101) · [Learning log](https://github.com/Ndifreke000/data-engineering-journey)
