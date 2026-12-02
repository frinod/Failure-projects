"""
app/analysis/technical/indicators.py
=====================================
Pure-function technical indicators operating on plain float lists.

No pandas dependency here -- these are deterministic, auditable numeric
routines so the validation agents can re-check them independently. Every
function returns a list aligned to the input length (leading None where the
indicator is not yet defined) or a scalar, and never raises on short input.
"""
from __future__ import annotations

import math
from typing import List, Optional, Sequence


def sma(values: Sequence[float], period: int) -> List[Optional[float]]:
    """Simple moving average. Leading entries are None until `period` samples."""
    out: List[Optional[float]] = [None] * len(values)
    if period <= 0 or len(values) < period:
        return out
    running = sum(values[:period])
    out[period - 1] = running / period
    for i in range(period, len(values)):
        running += values[i] - values[i - period]
        out[i] = running / period
    return out


def ema(values: Sequence[float], period: int) -> List[Optional[float]]:
    """Exponential moving average seeded with the SMA of the first `period`."""
    out: List[Optional[float]] = [None] * len(values)
    if period <= 0 or len(values) < period:
        return out
    k = 2.0 / (period + 1)
    seed = sum(values[:period]) / period
    out[period - 1] = seed
    prev = seed
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def rsi(values: Sequence[float], period: int = 14) -> List[Optional[float]]:
    """Wilder's RSI. Returns 0-100 values; None until enough data."""
    out: List[Optional[float]] = [None] * len(values)
    if len(values) <= period:
        return out
    gains, losses = 0.0, 0.0
    for i in range(1, period + 1):
        diff = values[i] - values[i - 1]
        gains += max(diff, 0.0)
        losses += max(-diff, 0.0)
    avg_gain = gains / period
    avg_loss = losses / period
    out[period] = _rsi_from(avg_gain, avg_loss)
    for i in range(period + 1, len(values)):
        diff = values[i] - values[i - 1]
        gain = max(diff, 0.0)
        loss = max(-diff, 0.0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        out[i] = _rsi_from(avg_gain, avg_loss)
    return out


def _rsi_from(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 4)


def macd(
    values: Sequence[float],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> dict:
    """MACD line, signal line, and histogram (lists aligned to input)."""
    ema_fast = ema(values, fast)
    ema_slow = ema(values, slow)
    macd_line: List[Optional[float]] = [
        (f - s) if (f is not None and s is not None) else None
        for f, s in zip(ema_fast, ema_slow)
    ]
    # Signal EMA over the defined portion of the MACD line.
    defined = [v for v in macd_line if v is not None]
    sig_defined = ema(defined, signal)
    signal_line: List[Optional[float]] = [None] * len(values)
    hist: List[Optional[float]] = [None] * len(values)
    offset = len(values) - len(defined)
    for j, s in enumerate(sig_defined):
        idx = offset + j
        signal_line[idx] = s
        if s is not None and macd_line[idx] is not None:
            hist[idx] = round(macd_line[idx] - s, 6)
    return {"macd": macd_line, "signal": signal_line, "histogram": hist}


def bollinger(values: Sequence[float], period: int = 20, mult: float = 2.0) -> dict:
    """Bollinger bands: upper, middle (SMA), lower."""
    mid = sma(values, period)
    upper: List[Optional[float]] = [None] * len(values)
    lower: List[Optional[float]] = [None] * len(values)
    for i in range(period - 1, len(values)):
        window = values[i - period + 1 : i + 1]
        mean = mid[i]
        if mean is None:
            continue
        var = sum((v - mean) ** 2 for v in window) / period
        sd = math.sqrt(var)
        upper[i] = round(mean + mult * sd, 4)
        lower[i] = round(mean - mult * sd, 4)
    return {"upper": upper, "middle": mid, "lower": lower}


def true_range(highs: Sequence[float], lows: Sequence[float], closes: Sequence[float]) -> List[float]:
    """True range series (first element is high-low)."""
    tr: List[float] = []
    for i in range(len(closes)):
        if i == 0:
            tr.append(highs[i] - lows[i])
        else:
            tr.append(max(
                highs[i] - lows[i],
                abs(highs[i] - closes[i - 1]),
                abs(lows[i] - closes[i - 1]),
            ))
    return tr


def atr(
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    period: int = 14,
) -> List[Optional[float]]:
    """Average true range (Wilder smoothing)."""
    out: List[Optional[float]] = [None] * len(closes)
    if len(closes) <= period:
        return out
    tr = true_range(highs, lows, closes)
    first = sum(tr[1 : period + 1]) / period
    out[period] = round(first, 4)
    prev = first
    for i in range(period + 1, len(closes)):
        prev = (prev * (period - 1) + tr[i]) / period
        out[i] = round(prev, 4)
    return out


def supertrend(
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    period: int = 10,
    mult: float = 3.0,
) -> dict:
    """
    Supertrend indicator. Returns direction ('up'/'down'/'neutral') per bar
    and the trend line value. Simplified standard implementation.
    """
    n = len(closes)
    direction: List[Optional[str]] = [None] * n
    line: List[Optional[float]] = [None] * n
    atr_vals = atr(highs, lows, closes, period)
    final_upper = final_lower = None
    for i in range(n):
        a = atr_vals[i]
        if a is None:
            continue
        hl2 = (highs[i] + lows[i]) / 2
        basic_upper = hl2 + mult * a
        basic_lower = hl2 - mult * a
        if final_upper is None:
            final_upper, final_lower = basic_upper, basic_lower
            direction[i] = "up" if closes[i] >= hl2 else "down"
            line[i] = round(final_lower if direction[i] == "up" else final_upper, 4)
            continue
        final_upper = min(basic_upper, final_upper) if closes[i - 1] <= final_upper else basic_upper
        final_lower = max(basic_lower, final_lower) if closes[i - 1] >= final_lower else basic_lower
        if closes[i] > final_upper:
            direction[i] = "up"
        elif closes[i] < final_lower:
            direction[i] = "down"
        else:
            direction[i] = direction[i - 1] or "neutral"
        line[i] = round(final_lower if direction[i] == "up" else final_upper, 4)
    return {"direction": direction, "line": line}


def last_defined(series: Sequence[Optional[float]]) -> Optional[float]:
    """Return the last non-None value in a series, or None."""
    for v in reversed(series):
        if v is not None:
            return v
    return None
