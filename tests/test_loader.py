"""The loader must be safe to run again, and must explain every row it refuses."""
import duckdb
import load
import make_sample
import pytest
import split_days


@pytest.fixture
def day(tmp_path):
    make_sample.write(tmp_path / "s.csv", normal=600, accounts=200)
    with open(tmp_path / "s.csv", "a") as f:
        f.write("2022/09/01 10:00,001,A,002,B,5.00,US Dollar,-5.00,US Dollar,Wire,0\n")
        f.write("2022/09/01 10:00,001,A,002,,5.00,US Dollar,5.00,US Dollar,Wire,7\n")
        f.write("2022/09/01 11:00,001,A,002,B,9.00,US Dollar,9.00,US Dollar,Wire,0\n" * 2)
        f.write("31 February,001,A,002,B,5.00,US Dollar,5.00,US Dollar,Wire,0\n")
    split_days.split(tmp_path / "s.csv", tmp_path / "landing")
    return tmp_path / "landing"


def snapshot(con):
    return con.execute("SELECT * FROM raw.transactions ORDER BY txn_id").fetchall()


def test_second_load_changes_nothing(day):
    con = duckdb.connect()
    first = load.load_day(con, "2022-09-01", day)
    before = snapshot(con)
    assert load.load_day(con, "2022-09-01", day) == first
    assert snapshot(con) == before


def test_bad_rows_are_kept_with_every_reason(day):
    con = duckdb.connect()
    rows, loaded, rejected = load.load_day(con, "2022-09-01", day)
    assert rejected == 2 and rows == loaded + rejected
    reasons = {r[0] for r in con.execute("SELECT reason FROM raw.rejects").fetchall()}
    assert reasons == {"amount paid is not above zero", "receiver is missing; label is not 0 or 1"}


def test_unreadable_dates_are_not_lost(day):
    con = duckdb.connect()
    assert load.load_day(con, "invalid", day) == (1, 0, 1)


def test_two_identical_payments_both_count(day):
    con = duckdb.connect()
    load.load_day(con, "2022-09-01", day)
    assert con.execute("SELECT count(*), count(DISTINCT txn_id) FROM raw.transactions WHERE amount_paid = 9").fetchone() == (2, 2)


def test_a_failed_load_leaves_the_day_as_it_was(day, monkeypatch):
    con = duckdb.connect()
    load.load_day(con, "2022-09-01", day)
    before = snapshot(con)
    monkeypatch.setattr(load, "STAGE", load.STAGE.replace("md5(raw_row", "md5(1 / 0 || error('stop') || raw_row"))
    with pytest.raises(duckdb.Error):
        load.load_day(con, "2022-09-01", day)
    assert snapshot(con) == before
