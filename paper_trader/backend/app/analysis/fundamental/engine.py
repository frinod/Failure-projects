"""
app/analysis/fundamental/engine.py
==================================
Fundamental analysis engine.

Pulls company fundamentals (PE, PB, ROE, margins, debt/equity, earnings growth)
and scores them into a FundamentalResult with a BULLISH / BEARISH / NEUTRAL
bias, which the debate and screening agents can cite as evidence.

Data source
-----------
  yfinance `.info` is the free source. It is slow and occasionally missing
  fields, so every metric is optional and the scorer degrades gracefully:
  a missing metric simply doesn't vote. The fetch runs in a worker thread.

Honesty note
------------
  Fundamental ratios describe value/quality, not short-term price direction.
  This engine produces a quality/value bias, explicitly NOT a price prediction.
  Thresholds are conventional heuristics, documented per rule and auditable.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class FundamentalResult:
    symbol: str
    bias: str = "NEUTRAL"            # BULLISH / BEARISH / NEUTRAL
    score: float = 0.0              # -1..+1 quality/value score
    pe: Optional[float] = None
    pb: Optional[float] = None
    roe: Optional[float] = None               # return on equity (fraction)
    profit_margin: Optional[float] = None
    debt_to_equity: Optional[float] = None
    earnings_growth: Optional[float] = None   # fraction
    market_cap: Optional[float] = None
    signals: List[str] = field(default_factory=list)
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol, "bias": self.bias, "score": round(self.score, 4),
            "pe": self.pe, "pb": self.pb, "roe": self.roe,
            "profit_margin": self.profit_margin, "debt_to_equity": self.debt_to_equity,
            "earnings_growth": self.earnings_growth, "market_cap": self.market_cap,
            "signals": self.signals, "error": self.error,
            "disclaimer": "Quality/value assessment, not a price prediction.",
        }


def score_fundamentals(info: Dict[str, Any], symbol: str) -> FundamentalResult:
    """
    Deterministic scorer over a yfinance-style info dict. Pure function so it
    is fully testable with mocked data (no network). Each present metric casts
    a weighted vote in [-1, +1]; the mean of cast votes is the score.
    """
    r = FundamentalResult(symbol=symbol)
    r.pe = _num(info.get("trailingPE"))
    r.pb = _num(info.get("priceToBook"))
    r.roe = _num(info.get("returnOnEquity"))
    r.profit_margin = _num(info.get("profitMargins"))
    r.debt_to_equity = _num(info.get("debtToEquity"))
    r.earnings_growth = _num(info.get("earningsGrowth"))
    r.market_cap = _num(info.get("marketCap"))

    votes: List[float] = []

    # PE: low-ish is value-positive; very high is negative. (Conventional.)
    if r.pe is not None and r.pe > 0:
        if r.pe < 15:
            votes.append(1.0); r.signals.append(f"PE {r.pe:.1f} is low (value).")
        elif r.pe > 40:
            votes.append(-1.0); r.signals.append(f"PE {r.pe:.1f} is high (expensive).")
        else:
            votes.append(0.0)

    # PB: below ~3 reasonable; very high negative.
    if r.pb is not None and r.pb > 0:
        if r.pb < 3:
            votes.append(0.6); r.signals.append(f"PB {r.pb:.1f} is reasonable.")
        elif r.pb > 8:
            votes.append(-0.6); r.signals.append(f"PB {r.pb:.1f} is rich.")
        else:
            votes.append(0.0)

    # ROE: higher is better quality.
    if r.roe is not None:
        if r.roe >= 0.15:
            votes.append(1.0); r.signals.append(f"ROE {r.roe*100:.0f}% is strong.")
        elif r.roe < 0.05:
            votes.append(-0.8); r.signals.append(f"ROE {r.roe*100:.0f}% is weak.")
        else:
            votes.append(0.2)

    # Profit margin: positive & healthy good; negative bad.
    if r.profit_margin is not None:
        if r.profit_margin >= 0.12:
            votes.append(0.8); r.signals.append(f"Profit margin {r.profit_margin*100:.0f}% healthy.")
        elif r.profit_margin < 0:
            votes.append(-1.0); r.signals.append("Negative profit margin (loss-making).")
        else:
            votes.append(0.1)

    # Debt/equity: lower is safer. yfinance reports this as a percentage-like number.
    if r.debt_to_equity is not None:
        de = r.debt_to_equity / 100.0 if r.debt_to_equity > 5 else r.debt_to_equity
        if de < 0.5:
            votes.append(0.6); r.signals.append(f"Low leverage (D/E {de:.2f}).")
        elif de > 2.0:
            votes.append(-0.8); r.signals.append(f"High leverage (D/E {de:.2f}).")
        else:
            votes.append(0.0)

    # Earnings growth: positive good.
    if r.earnings_growth is not None:
        if r.earnings_growth >= 0.10:
            votes.append(1.0); r.signals.append(f"Earnings growth {r.earnings_growth*100:.0f}%.")
        elif r.earnings_growth < 0:
            votes.append(-0.8); r.signals.append(f"Earnings shrinking ({r.earnings_growth*100:.0f}%).")
        else:
            votes.append(0.2)

    if not votes:
        r.error = "no_fundamental_data"
        return r

    r.score = round(sum(votes) / len(votes), 4)
    if r.score >= 0.25:
        r.bias = "BULLISH"
    elif r.score <= -0.25:
        r.bias = "BEARISH"
    else:
        r.bias = "NEUTRAL"
    return r


def _num(v) -> Optional[float]:
    try:
        if v is None:
            return None
        f = float(v)
        return f
    except (TypeError, ValueError):
        return None


class FundamentalEngine:
    """Fetches fundamentals (yfinance) and scores them. Never raises."""

    def __init__(self) -> None:
        from app.core.config import get_settings
        self._suffix = get_settings().default_suffix

    async def analyse(self, symbol: str) -> FundamentalResult:
        full = symbol if "." in symbol else f"{symbol}{self._suffix}"
        try:
            info = await asyncio.to_thread(self._fetch_info, full)
        except Exception as exc:  # noqa: BLE001
            return FundamentalResult(symbol=symbol, error=str(exc))
        if not info:
            return FundamentalResult(symbol=symbol, error="no_info")
        return score_fundamentals(info, symbol)

    def _fetch_info(self, full: str) -> Dict[str, Any]:
        import yfinance as yf
        return yf.Ticker(full).info or {}
