"""Unit tests for the calculations, plus checks on the saved data and loaded database."""
import re

import numpy as np
import pandas as pd
import pytest

from src import analyze, config as c, load, prepare


def frame(close, dist=None, split=None):
    n = len(close)
    return pd.DataFrame({"date": pd.date_range("2020-01-01", periods=n).strftime("%Y-%m-%d"), "close_yahoo": close,
                         "distribution": dist or [0.0] * n, "split_ratio": split or [0.0] * n})


def test_pseudo_split_restores_only_earlier_prices():
    out = prepare.undo_pseudo_splits(frame([100.0, 100.0, 98.0], split=[0, 0.95, 0]))
    assert out["close"].tolist() == pytest.approx([95.0, 100.0, 98.0])


def test_real_split_is_left_alone():
    out = prepare.undo_pseudo_splits(frame([50.0, 51.0], split=[0, 2.0]))
    assert out["close"].tolist() == [50.0, 51.0]


def test_total_return_includes_distribution():
    df = frame([100.0, 99.0], dist=[0, 2.0]).rename(columns={"close_yahoo": "close"})
    assert prepare.total_return_index(df).tolist() == pytest.approx([100.0, 101.0])


@pytest.mark.parametrize("text,value", [("$6.93 Billion", 6.93e9), ("$411,000", 411000), ("$60.70", 60.7)])
def test_money(text, value):
    assert prepare.money(text) == pytest.approx(value)


def test_cagr_and_drawdown():
    s = pd.Series([100.0, 50.0, 121.0], index=pd.to_datetime(["2020-01-01", "2021-01-01", "2022-01-01"]))
    assert analyze.cagr(s, 2) == pytest.approx(0.10)
    assert analyze.max_drawdown(s) == pytest.approx(-0.5)


def test_ols_recovers_known_coefficients():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(500, 2))
    beta, t, r2 = analyze.ols(1 + 2 * x[:, 0] - 3 * x[:, 1] + rng.normal(scale=0.01, size=500), x)
    assert beta == pytest.approx([1, 2, -3], abs=0.01) and r2 > 0.99


def test_refinancing_stress():
    df = analyze.refinancing_stress(debt=1000, units=100, affo_unit=2.0, dist_unit=1.8, shocks=(0, 1))
    assert df["affo_payout"].tolist() == pytest.approx([90.0, 100 * 1.8 / 1.9])


def test_every_filing_value_appears_in_its_evidence():
    raw = pd.read_csv(c.RAW / "filing_metrics.csv", dtype={"value": str})
    assert len(raw) == sum(len(p) for p in c.FILING_PATTERNS.values())
    for r in raw.itertuples():
        found = re.search(c.FILING_PATTERNS[r.ticker][r.metric], r.evidence)
        assert found and found.group(1).replace(",", "") == r.value, (r.ticker, r.metric)


def test_load_matches_processed_files(tmp_path):
    from sqlalchemy import create_engine, text
    prepare.run()
    url = f"sqlite:///{(tmp_path / 't.db').as_posix()}"
    load.run(url)
    load.run(url)  # a second load must replace, not duplicate
    engine = create_engine(url)
    with engine.connect() as con:
        for table in load.md.sorted_tables:
            n = con.execute(text(f"SELECT COUNT(*) FROM {table.name}")).scalar()
            assert n == len(pd.read_csv(c.PROCESSED / f"{table.name}.csv"))
        assert con.execute(text("SELECT COUNT(*) FROM v_peer_scorecard_input")).scalar() == len(c.REITS)
        assert con.execute(text("PRAGMA foreign_key_check")).fetchall() == []
    engine.dispose()
