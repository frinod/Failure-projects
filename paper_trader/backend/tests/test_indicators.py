"""Tests for the pure-function technical indicators."""
import math

from app.analysis.technical import indicators as ind


def test_sma_basic():
    vals = [1, 2, 3, 4, 5]
    out = ind.sma(vals, 3)
    assert out[:2] == [None, None]
    assert out[2] == 2.0 and out[3] == 3.0 and out[4] == 4.0


def test_sma_short_input_all_none():
    assert ind.sma([1, 2], 5) == [None, None]


def test_ema_converges_up_for_uptrend():
    vals = list(range(1, 50))
    e = ind.ema(vals, 10)
    assert ind.last_defined(e) is not None
    assert ind.last_defined(e) < vals[-1]  # EMA lags a rising series


def test_rsi_bounds():
    vals = [100 + (i % 5) for i in range(60)]
    r = [x for x in ind.rsi(vals, 14) if x is not None]
    assert r and all(0 <= x <= 100 for x in r)


def test_rsi_all_gains_is_100():
    vals = list(range(1, 40))
    assert ind.last_defined(ind.rsi(vals, 14)) == 100.0


def test_macd_histogram_defined():
    vals = [math.sin(i / 5) * 10 + 100 for i in range(80)]
    d = ind.macd(vals)
    assert ind.last_defined(d["histogram"]) is not None


def test_atr_positive():
    highs = [10 + i for i in range(40)]
    lows = [9 + i for i in range(40)]
    closes = [9.5 + i for i in range(40)]
    a = ind.last_defined(ind.atr(highs, lows, closes, 14))
    assert a is not None and a > 0


def test_supertrend_direction_up_in_uptrend():
    n = 60
    highs = [100 + i for i in range(n)]
    lows = [99 + i for i in range(n)]
    closes = [99.5 + i for i in range(n)]
    st = ind.supertrend(highs, lows, closes)
    last_dir = next((d for d in reversed(st["direction"]) if d), None)
    assert last_dir == "up"
