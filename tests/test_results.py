"""Checks on the warehouse that run_all.py built from the sample data."""
import json
from collections import Counter

import make_sample
import pytest

from common import REPORTS, WAREHOUSE, connect

pytestmark = pytest.mark.skipif(not WAREHOUSE.exists(), reason="run run_all.py on the sample first")


@pytest.fixture(scope="module")
def con():
    with connect(read_only=True) as c:
        if c.execute("SELECT count(*) FROM raw.transactions").fetchone()[0] > 100_000:
            pytest.skip("these checks are for the sample data")
        yield c


def test_features_only_use_the_past(con):
    """Rebuild one feature by hand for 200 payments and compare."""
    wrong = con.execute("""
        WITH s AS (SELECT * FROM features.ftr_transactions WHERE NOT is_self_transfer ORDER BY txn_id LIMIT 200)
        SELECT count(*) FROM s WHERE sender_out_count_4d <> (
            SELECT count(*) FROM marts.fct_transactions f WHERE f.sender_id = s.sender_id AND NOT f.is_self_transfer
              AND f.txn_ts < s.txn_ts AND f.txn_ts >= s.txn_ts - INTERVAL 4 DAY)""").fetchone()[0]
    assert wrong == 0


def test_exchange_rate_comes_from_the_data(con):
    assert con.execute("SELECT round(usd_per_unit, 3) FROM marts.dim_currency WHERE currency = 'Euro'").fetchone()[0] == 1.176


def test_every_planted_scheme_is_found(con):
    planted = Counter(k for k, _ in make_sample.build()[1])
    found = json.loads((REPORTS / "detectors.json").read_text())["by_typology"]
    assert {k: found[k]["right"] >= n for k, n in planted.items()} == dict.fromkeys(planted, True)
