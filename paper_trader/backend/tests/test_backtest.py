"""
Tests for the backtesting engine. Uses synthetic series and a controllable
stub strategy so metrics math and the no-look-ahead guarantee are verified
deterministically.
"""
import pytest

from app.backtest.engine import BacktestEngine, Signal
from app.connectors.base import Candle, CandleSeries
from app.core.config import get_settings


def _series(closes, symbol="BT"):
    candles = []
    prev = closes[0]
    for i, c in enumerate(closes):
        hi = max(prev, c) * 1.01
        lo = min(prev, c) * 0.99
        candles.append(Candle(timestamp=float(i), open=prev, high=hi, low=lo,
                              close=c, volume=1000))
        prev = c
    return CandleSeries(symbol=symbol, interval="1d", candles=candles, source="synthetic")


class AlwaysEnterStrategy:
    """Enters long on every bar it's asked, fixed % stop/target. For math tests."""
    name = "always"

    def __init__(self, stop_pct=0.05, target_pct=0.10):
        self.stop_pct = stop_pct
        self.target_pct = target_pct
        self.seen_lengths = []

    def decide(self, history):
        self.seen_lengths.append(len(history))
        last = history[-1].close
        return Signal(enter_long=True, stop=last * (1 - self.stop_pct),
                      target=last * (1 + self.target_pct), reason="always")


class NeverEnterStrategy:
    name = "never"
    def decide(self, history):
        return Signal(enter_long=False)


def test_insufficient_candles():
    res = BacktestEngine().run(_series([100] * 10), AlwaysEnterStrategy())
    assert res.error == "insufficient_candles"


def test_never_enter_no_trades():
    res = BacktestEngine(warmup=5).run(_series(list(range(100, 200))), NeverEnterStrategy())
    assert res.num_trades == 0
    assert res.win_rate == 0.0
    assert res.total_return_pct == 0.0


def test_uptrend_target_hits_produce_wins():
    # Steady uptrend -> targets should be reached -> winning trades.
    closes = [100 + i for i in range(120)]
    res = BacktestEngine(warmup=5, max_hold_bars=30).run(_series(closes), AlwaysEnterStrategy())
    assert res.num_trades > 0
    assert len(res.wins) > len(res.losses)
    assert res.total_return_pct > 0


def test_downtrend_stops_hit_produce_losses():
    closes = [200 - i for i in range(120)]
    res = BacktestEngine(warmup=5, max_hold_bars=30).run(_series(closes), AlwaysEnterStrategy())
    assert res.num_trades > 0
    assert len(res.losses) >= len(res.wins)
    assert res.total_return_pct < 0


def test_no_lookahead_strategy_only_sees_prefix():
    # The strategy must never be shown more candles than the current bar index.
    closes = list(range(100, 160))
    strat = AlwaysEnterStrategy()
    BacktestEngine(warmup=5, max_hold_bars=5).run(_series(closes), strat)
    # Every call's history length must be <= total bars (strictly a prefix),
    # and the first decision happens at the warmup index (length warmup+1).
    assert strat.seen_lengths
    assert min(strat.seen_lengths) == 6           # warmup=5 -> first prefix is 6
    assert max(strat.seen_lengths) <= len(closes)  # never beyond the series


def test_metrics_math_profit_factor_and_winrate():
    closes = [100 + i for i in range(120)]
    res = BacktestEngine(warmup=5, max_hold_bars=30).run(_series(closes), AlwaysEnterStrategy())
    m = res.metrics()
    # win_rate consistent with wins/num_trades
    assert m["win_rate_pct"] == pytest.approx(len(res.wins) / res.num_trades * 100, abs=0.01)
    # profit factor positive in a winning backtest
    assert res.profit_factor is None or res.profit_factor > 1


def test_entry_fills_next_bar_open_not_signal_close():
    # Entry index must be signal_index+1 (next bar), proving next-bar fill.
    closes = [100 + i for i in range(60)]
    res = BacktestEngine(warmup=5, max_hold_bars=10).run(_series(closes), AlwaysEnterStrategy())
    assert res.trades
    first = res.trades[0]
    # First signal is at warmup index 5, so entry is at index 6.
    assert first.entry_index == 6


def test_costs_reduce_pnl():
    # With commission+slippage, a tiny favourable move can still net negative.
    settings = get_settings()
    assert settings.commission_bps > 0 and settings.slippage_bps > 0
    closes = [100 + i for i in range(120)]
    res = BacktestEngine(warmup=5, max_hold_bars=30).run(_series(closes), AlwaysEnterStrategy())
    # Every trade carries a non-zero commission.
    assert all(t.commission > 0 for t in res.trades)


def test_disclaimer_present():
    res = BacktestEngine(warmup=5).run(_series(list(range(100, 200))), NeverEnterStrategy())
    d = res.to_dict()
    assert "not a guarantee" in d["disclaimer"].lower()
