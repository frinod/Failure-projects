"""
app/analysis/technical/engine.py
================================
TechnicalAnalysisEngine -- aggregates indicators + candlestick patterns into
one structured, auditable TA result for a symbol.

The result carries every component signal (not just the aggregate) so the
validation agents can inspect and re-check each contribution. Output uses an
overall BUY / SELL / HOLD label with a 0-100 confidence that is explicitly a
weighted vote, never a guarantee.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.analysis.technical import indicators as ind
from app.analysis.technical.patterns import PatternHit, detect_patterns
from app.connectors.base import CandleSeries


@dataclass
class TAResult:
    symbol: str
    interval: str
    signal: str = "HOLD"              # BUY / SELL / HOLD
    confidence: float = 0.0           # 0-100, weighted vote strength
    score: float = 0.0                # -1..+1 net directional score
    last_price: float = 0.0
    rsi: Optional[float] = None
    macd_hist: Optional[float] = None
    ema_fast: Optional[float] = None
    ema_slow: Optional[float] = None
    atr: Optional[float] = None
    supertrend: Optional[str] = None
    nearest_support: Optional[float] = None
    nearest_resistance: Optional[float] = None
    patterns: List[PatternHit] = field(default_factory=list)
    components: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol, "interval": self.interval,
            "signal": self.signal, "confidence": round(self.confidence, 2),
            "score": round(self.score, 4), "last_price": self.last_price,
            "rsi": self.rsi, "macd_hist": self.macd_hist,
            "ema_fast": self.ema_fast, "ema_slow": self.ema_slow,
            "atr": self.atr, "supertrend": self.supertrend,
            "nearest_support": self.nearest_support,
            "nearest_resistance": self.nearest_resistance,
            "patterns": [
                {"name": p.name, "direction": p.direction,
                 "strength": p.strength, "bar_index": p.bar_index}
                for p in self.patterns
            ],
            "components": self.components,
            "error": self.error,
        }


def find_support_resistance(
    highs: List[float], lows: List[float], last_price: float
) -> Dict[str, Optional[float]]:
    """
    Nearest support below and resistance above the last price, using swing
    pivots (a local low/high over a small window).
    """
    supports: List[float] = []
    resistances: List[float] = []
    w = 3
    for i in range(w, len(lows) - w):
        if lows[i] == min(lows[i - w : i + w + 1]):
            supports.append(lows[i])
        if highs[i] == max(highs[i - w : i + w + 1]):
            resistances.append(highs[i])
    below = [s for s in supports if s < last_price]
    above = [r for r in resistances if r > last_price]
    return {
        "support": round(max(below), 4) if below else None,
        "resistance": round(min(above), 4) if above else None,
    }


class TechnicalAnalysisEngine:
    """Computes a full TA snapshot from a CandleSeries."""

    def analyse(self, series: CandleSeries) -> TAResult:
        if not series.ok:
            return TAResult(symbol=series.symbol, interval=series.interval,
                            error=series.error or "no_data")
        closes = series.closes
        highs = series.highs
        lows = series.lows
        if len(closes) < 30:
            return TAResult(symbol=series.symbol, interval=series.interval,
                            error="insufficient_candles")

        last = closes[-1]
        rsi_v = ind.last_defined(ind.rsi(closes, 14))
        macd_d = ind.macd(closes)
        macd_hist = ind.last_defined(macd_d["histogram"])
        ema_fast = ind.last_defined(ind.ema(closes, 9))
        ema_slow = ind.last_defined(ind.ema(closes, 21))
        atr_v = ind.last_defined(ind.atr(highs, lows, closes, 14))
        st = ind.supertrend(highs, lows, closes)
        st_dir = next((d for d in reversed(st["direction"]) if d is not None), None)
        patterns = detect_patterns(series.candles, window=5)
        sr = find_support_resistance(highs, lows, last)

        # ── Weighted directional vote ─────────────────────────────────
        votes: Dict[str, float] = {}

        if ema_fast is not None and ema_slow is not None:
            votes["ema_cross"] = 1.0 if ema_fast > ema_slow else -1.0
        if rsi_v is not None:
            if rsi_v < 30:
                votes["rsi"] = 1.0          # oversold -> bullish
            elif rsi_v > 70:
                votes["rsi"] = -1.0         # overbought -> bearish
            else:
                votes["rsi"] = round((50 - rsi_v) / 50, 3) * 0.5
        if macd_hist is not None:
            votes["macd"] = 1.0 if macd_hist > 0 else -1.0
        if st_dir in ("up", "down"):
            votes["supertrend"] = 1.0 if st_dir == "up" else -1.0

        # Pattern contribution: most recent hit dominates.
        if patterns:
            top = patterns[0]
            pat_vote = {"bullish": 1.0, "bearish": -1.0, "neutral": 0.0}[top.direction]
            votes["pattern"] = round(pat_vote * top.strength, 3)

        weights = {"ema_cross": 1.0, "rsi": 0.8, "macd": 1.0,
                   "supertrend": 1.2, "pattern": 1.0}
        wsum = sum(weights.get(k, 1.0) for k in votes)
        score = (sum(votes[k] * weights.get(k, 1.0) for k in votes) / wsum) if wsum else 0.0

        if score >= 0.25:
            signal = "BUY"
        elif score <= -0.25:
            signal = "SELL"
        else:
            signal = "HOLD"
        confidence = round(min(abs(score), 1.0) * 100, 2)

        return TAResult(
            symbol=series.symbol, interval=series.interval,
            signal=signal, confidence=confidence, score=round(score, 4),
            last_price=last, rsi=rsi_v, macd_hist=macd_hist,
            ema_fast=ema_fast, ema_slow=ema_slow, atr=atr_v, supertrend=st_dir,
            nearest_support=sr["support"], nearest_resistance=sr["resistance"],
            patterns=patterns,
            components={"votes": votes, "weights": weights},
        )
