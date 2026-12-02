"""
app/analysis/technical/patterns.py
===================================
Candlestick geometry + pattern recognition.

Operates on Candle objects. Every pattern function is deterministic and
documents its rule so a validation agent can audit it. Patterns return a
PatternHit (name, direction, strength 0-1, bar_index) or None.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from app.connectors.base import Candle


@dataclass
class CandleGeometry:
    """Decomposed geometry of a single candle."""
    body: float            # abs(close-open)
    range_: float          # high-low
    upper_wick: float
    lower_wick: float
    bullish: bool
    body_pct: float        # body / range
    upper_wick_pct: float
    lower_wick_pct: float


@dataclass
class PatternHit:
    name: str
    direction: str         # 'bullish' | 'bearish' | 'neutral'
    strength: float        # 0.0 - 1.0
    bar_index: int


def geometry(c: Candle) -> CandleGeometry:
    rng = max(c.high - c.low, 1e-9)
    body = abs(c.close - c.open)
    upper = c.high - max(c.open, c.close)
    lower = min(c.open, c.close) - c.low
    return CandleGeometry(
        body=round(body, 6), range_=round(rng, 6),
        upper_wick=round(upper, 6), lower_wick=round(lower, 6),
        bullish=c.close >= c.open,
        body_pct=round(body / rng, 4),
        upper_wick_pct=round(upper / rng, 4),
        lower_wick_pct=round(lower / rng, 4),
    )


# ── Single-candle patterns ────────────────────────────────────────────────

def is_doji(c: Candle, body_thresh: float = 0.1) -> bool:
    """Body is a small fraction of the range -> indecision."""
    return geometry(c).body_pct <= body_thresh


def is_hammer(c: Candle) -> bool:
    """Small body near the top, long lower wick -> bullish reversal."""
    g = geometry(c)
    return g.lower_wick_pct >= 0.5 and g.upper_wick_pct <= 0.15 and g.body_pct <= 0.35


def is_shooting_star(c: Candle) -> bool:
    """Small body near the bottom, long upper wick -> bearish reversal."""
    g = geometry(c)
    return g.upper_wick_pct >= 0.5 and g.lower_wick_pct <= 0.15 and g.body_pct <= 0.35


def is_marubozu(c: Candle) -> bool:
    """Full body, tiny wicks -> strong directional conviction."""
    g = geometry(c)
    return g.body_pct >= 0.9


# ── Two-candle patterns ────────────────────────────────────────────────────

def is_bullish_engulfing(prev: Candle, cur: Candle) -> bool:
    gp = geometry(prev)
    return (not gp.bullish and geometry(cur).bullish
            and cur.close >= prev.open and cur.open <= prev.close)


def is_bearish_engulfing(prev: Candle, cur: Candle) -> bool:
    gp = geometry(prev)
    return (gp.bullish and not geometry(cur).bullish
            and cur.open >= prev.close and cur.close <= prev.open)


# ── Three-candle patterns ──────────────────────────────────────────────────

def is_morning_star(a: Candle, b: Candle, c: Candle) -> bool:
    """Bearish, small-body, strong-bullish -> bullish reversal."""
    return (not geometry(a).bullish and geometry(b).body_pct <= 0.3
            and geometry(c).bullish and c.close > (a.open + a.close) / 2)


def is_evening_star(a: Candle, b: Candle, c: Candle) -> bool:
    """Bullish, small-body, strong-bearish -> bearish reversal."""
    return (geometry(a).bullish and geometry(b).body_pct <= 0.3
            and not geometry(c).bullish and c.close < (a.open + a.close) / 2)


# ── Scanner ────────────────────────────────────────────────────────────────

def detect_patterns(candles: List[Candle], window: int = 5) -> List[PatternHit]:
    """
    Scan the last `window` bars and return detected pattern hits, most recent
    first. Only looks at the tail so it reflects current price action.
    """
    hits: List[PatternHit] = []
    n = len(candles)
    if n == 0:
        return hits
    start = max(0, n - window)

    for i in range(start, n):
        c = candles[i]
        if is_hammer(c):
            hits.append(PatternHit("hammer", "bullish", 0.6, i))
        if is_shooting_star(c):
            hits.append(PatternHit("shooting_star", "bearish", 0.6, i))
        if is_doji(c):
            hits.append(PatternHit("doji", "neutral", 0.3, i))
        if is_marubozu(c):
            direction = "bullish" if geometry(c).bullish else "bearish"
            hits.append(PatternHit("marubozu", direction, 0.7, i))
        if i >= 1:
            prev = candles[i - 1]
            if is_bullish_engulfing(prev, c):
                hits.append(PatternHit("bullish_engulfing", "bullish", 0.75, i))
            if is_bearish_engulfing(prev, c):
                hits.append(PatternHit("bearish_engulfing", "bearish", 0.75, i))
        if i >= 2:
            a, b = candles[i - 2], candles[i - 1]
            if is_morning_star(a, b, c):
                hits.append(PatternHit("morning_star", "bullish", 0.8, i))
            if is_evening_star(a, b, c):
                hits.append(PatternHit("evening_star", "bearish", 0.8, i))

    hits.sort(key=lambda h: h.bar_index, reverse=True)
    return hits
