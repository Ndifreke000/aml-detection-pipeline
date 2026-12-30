#!/usr/bin/env bash
# Get the IBM data (476 MB, CDLA-Sharing-1.0 licence) from its public Kaggle page. No account needed.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data/raw
base=https://www.kaggle.com/api/v1/datasets/download/ealtman2019/ibm-transactions-for-anti-money-laundering-aml
for f in HI-Small_Patterns.txt HI-Small_Trans.csv; do
  [ -f "data/raw/$f" ] && continue
  curl -fL --retry 5 -o "data/raw/$f.part" "$base/$f"
  mv "data/raw/$f.part" "data/raw/$f"
done
size=$(wc -c < data/raw/HI-Small_Trans.csv)
[ "$size" -eq 475664283 ] || { echo "HI-Small_Trans.csv is $size bytes, expected 475664283. Delete it and try again."; exit 1; }
