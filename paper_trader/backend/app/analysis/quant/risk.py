"""
app/analysis/quant/risk.py
==========================
Risk and position-sizing math. Pure functions, auditable, never raise.

Covers the "mathematical & quant analytics" requirement: reward:risk,
volatility, position sizing, and max drawdown.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass
class RiskAssessment:
    reward_risk: Optional[float] = None
    risk_per_share: Optional[float] = None
    reward_per_share: Optional[float] = None
    position_size: Optional[int] = None       # shares, given risk budget
    capital_at_risk: Optional[float] = None
    annualised_vol_pct: Optional[float] = None
    max_drawdown_pct: Optional[float] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "reward_risk": self.reward_risk,
            "risk_per_share": self.risk_per_share,
            "reward_per_share": self.reward_per_share,
            "position_size": self.position_size,
            "capital_at_risk": self.capital_at_risk,
            "annualised_vol_pct": self.annualised_vol_pct,
            "max_drawdown_pct": self.max_drawdown_pct,
            "error": self.error,
        }


def reward_risk_ratio(entry: float, target: float, stop: float) -> Optional[float]:
    """(reward)/(risk). None if the stop is not below entry (for a long)."""
    risk = entry - stop
    reward = target - entry
    if risk <= 0:
        return None
    return round(reward / risk, 4)


def position_size(entry: float, stop: float, risk_budget: float) -> Optional[int]:
    """Shares to buy so that a stop-out loses at most `risk_budget`."""
    risk_per_share = entry - stop
    if (math.isnan(risk_per_share) or math.isnan(risk_budget)
            or risk_per_share <= 0 or risk_budget <= 0):
        return None
    return int(risk_budget // risk_per_share)


def annualised_volatility(closes: List[float], periods_per_year: int = 252) -> Optional[float]:
    """Annualised volatility (%) from daily closes."""
    if len(closes) < 3:
        return None
    rets = [math.log(closes[i] / closes[i - 1])
            for i in range(1, len(closes)) if closes[i - 1] > 0 and closes[i] > 0]
    if len(rets) < 2:
        return None
    mu = sum(rets) / len(rets)
    var = sum((r - mu) ** 2 for r in rets) / (len(rets) - 1)
    return round(math.sqrt(var) * math.sqrt(periods_per_year) * 100, 4)


def max_drawdown(closes: List[float]) -> Optional[float]:
    """Largest peak-to-trough decline (%) over the series."""
    if len(closes) < 2:
        return None
    peak = closes[0]
    mdd = 0.0
    for p in closes:
        peak = max(peak, p)
        if peak > 0:
            mdd = min(mdd, (p - peak) / peak)
    return round(abs(mdd) * 100, 4)


def assess(
    entry: float,
    target: float,
    stop: float,
    closes: List[float],
    risk_budget: float = 10_000.0,
) -> RiskAssessment:
    """Full risk assessment for a proposed long trade."""
    if entry <= 0:
        return RiskAssessment(error="invalid_entry")
    rr = reward_risk_ratio(entry, target, stop)
    return RiskAssessment(
        reward_risk=rr,
        risk_per_share=round(entry - stop, 4) if stop else None,
        reward_per_share=round(target - entry, 4) if target else None,
        position_size=position_size(entry, stop, risk_budget),
        capital_at_risk=round((entry - stop) * position_size(entry, stop, risk_budget), 2)
        if position_size(entry, stop, risk_budget) else None,
        annualised_vol_pct=annualised_volatility(closes),
        max_drawdown_pct=max_drawdown(closes),
    )
