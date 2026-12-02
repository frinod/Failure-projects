"""Tests for candlestick geometry and pattern detection."""
from app.analysis.technical.patterns import (
    detect_patterns,
    geometry,
    is_bearish_engulfing,
    is_bullish_engulfing,
    is_doji,
    is_hammer,
    is_shooting_star,
)
from app.connectors.base import Candle


def _c(o, h, l, cl):
    return Candle(timestamp=0.0, open=o, high=h, low=l, close=cl, volume=1.0)


def test_geometry_bullish_body():
    g = geometry(_c(100, 110, 99, 108))
    assert g.bullish is True
    assert g.body == 8.0
    assert 0 < g.body_pct <= 1


def test_doji_small_body():
    assert is_doji(_c(100, 105, 95, 100.2)) is True


def test_hammer_long_lower_wick():
    # small body at top, long lower wick
    assert is_hammer(_c(108, 110, 95, 109)) is True


def test_shooting_star_long_upper_wick():
    assert is_shooting_star(_c(101, 115, 100, 100.5)) is True


def test_bullish_engulfing():
    prev = _c(100, 101, 95, 96)      # bearish
    cur = _c(95, 103, 94, 102)       # bullish engulfs
    assert is_bullish_engulfing(prev, cur) is True


def test_bearish_engulfing():
    prev = _c(96, 103, 95, 102)      # bullish
    cur = _c(103, 104, 94, 95)       # bearish engulfs
    assert is_bearish_engulfing(prev, cur) is True


def test_detect_patterns_returns_recent_first():
    candles = [_c(100, 101, 99, 100.1)] * 3          # dojis
    candles.append(_c(100, 101, 95, 96))              # bearish
    candles.append(_c(95, 103, 94, 102))              # bullish engulfing
    hits = detect_patterns(candles, window=5)
    assert hits
    # most recent bar index first
    assert hits[0].bar_index >= hits[-1].bar_index
    assert any(h.name == "bullish_engulfing" for h in hits)
