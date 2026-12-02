import numpy as np
import pandas as pd
import pytest

from engine import backtest as bt, data, strategies as st

SYMS = ["RELIANCE", "TCS", "SBIN"]


@pytest.fixture(scope="module")
def ds():
    return bt.Dataset(data.generate_universe(days=120, seed=5, symbols=SYMS))


def test_generated_history_is_valid_and_has_regimes_and_gaps():
    U = data.generate_universe(days=300, seed=2, symbols=["TCS"])
    df = U["TCS"]
    assert data.validate_bars(df) == []
    assert df.groupby("day").size().eq(data.BARS_PER_DAY).all()
    assert data.tag_regimes(df).nunique() >= 3


def test_validate_bars_detects_problems():
    df = data.generate_universe(days=10, seed=1, symbols=["TCS"])["TCS"].copy()
    df.loc[5, "h"] = df.loc[5, "l"] - 1
    df = pd.concat([df, df.iloc[[0]]])
    issues = " ".join(data.validate_bars(df))
    assert "invalid OHLC" in issues and "duplicate" in issues


def test_csv_import_roundtrip(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("Date,Open,High,Low,Close,Volume\n2026-01-05 09:15,100,101,99,100.5,1000\n2026-01-05 09:20,100.5,102,100,101,1500\n")
    df = data.load_csv(str(p))
    assert list(df.columns[:6]) == ["t", "o", "h", "l", "c", "v"] and len(df) == 2 and df.day.iloc[0] == "2026-01-05"
    p.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError):
        data.load_csv(str(p))


@pytest.mark.parametrize("name", ["ema_cross", "rsi_reversion", "breakout", "supertrend", "custom"])
def test_signals_have_no_lookahead(ds, name):
    df = ds.data["RELIANCE"]
    full = st.prepare(name, {}, df)["side"]
    k = 4000
    part = st.prepare(name, {}, df.iloc[:k].reset_index(drop=True))["side"]
    assert np.array_equal(full[:k - 1], part[:k - 1])    # future bars cannot change past signals


def test_trades_are_intraday_costed_and_entered_at_next_open(ds):
    df = ds.data["TCS"]
    r = bt.run_backtest(df, "ema_cross", {}, symbol="TCS")
    assert r.trades, "expected some trades"
    for t in r.trades:
        d0 = pd.Timestamp(t["opened_at"], unit="s", tz="UTC").tz_convert("Asia/Kolkata").date()
        d1 = pd.Timestamp(t["closed_at"], unit="s", tz="UTC").tz_convert("Asia/Kolkata").date()
        assert d0 == d1                                  # never held overnight
        assert t["costs"] > 0 and t["net_pnl"] < t["gross_pnl"]
        assert t["initial_stop"] is not None
    # entry price must be a bar's open plus adverse slippage, not a close
    opens = set(np.round(df["o"].values, 2))
    t = r.trades[0]
    base = t["entry_price"] / (1 + 0.0005) if t["side"] == "LONG" else t["entry_price"] / (1 - 0.0005)
    assert any(abs(base - o) < 0.02 for o in opens)


def test_split_is_chronological_and_disjoint(ds):
    sp = ds.split()
    assert sp["train"][1] == sp["validation"][0] and sp["validation"][1] == sp["test"][0]
    assert sp["test"][1] == len(ds.days)


def test_evaluate_pools_and_reports_regimes(ds):
    r = bt.evaluate(ds, "breakout", {}, ds.split()["train"], SYMS)
    m = r["metrics"]
    assert m["trades"] == len(r["trades"]) > 0
    assert sum(g["trades"] for g in r["by_regime"].values()) == m["trades"]
    assert m["total_costs"] > 0


def test_score_rejects_thin_samples():
    assert bt.score({"trades": 5, "expectancy_R": 3.0, "max_dd_pct": 0}) == float("-inf")


def test_optimizer_counts_candidates_and_sorts(ds):
    out = bt.optimize(ds, "ema_cross", ds.split()["train"], st.DEFAULTS["ema_cross"], n_candidates=6, seed=1, symbols=SYMS, min_trades=10)
    assert len(out) >= 2
    scores = [o["score"] for o in out]
    assert scores == sorted(scores, reverse=True)


def test_bootstrap_paths_sane():
    out = bt.bootstrap_paths([100, -50, 80, -40, 120, -60, 90, -30], 1_000_000, sims=500)
    assert 0 < out["p_profit"] <= 1 and out["final_p5"] <= out["final_p50"] <= out["final_p95"]
    assert bt.bootstrap_paths([1, 2], 1e6)["sims"] == 0


def test_custom_strategy_runs(ds):
    r = bt.evaluate(ds, "custom", {"entry_long": "crossover(c, ema(c, 30)) and relvol(20) > 1.0", "entry_short": ""},
                    ds.split()["train"], SYMS)
    assert r["metrics"]["trades"] >= 0
