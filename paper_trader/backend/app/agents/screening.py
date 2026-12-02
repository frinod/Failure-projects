"""
app/agents/screening.py
=======================
Bull/Bear screening agent -- categorises and ranks a symbol as a bullish or
bearish opportunity, combining the TA signal with Monte Carlo odds.

Produces a signed opportunity score (-100..+100) and a bias label so a
watchlist can be sorted into bull/bear buckets, as the vision requires.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from app.agents.base import AgentReport, AnalysisBundle, BaseAgent


@dataclass
class ScreenResult:
    symbol: str
    bias: str                 # BULLISH / BEARISH / NEUTRAL
    opportunity_score: float  # -100 (strong bear) .. +100 (strong bull)
    rationale: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"symbol": self.symbol, "bias": self.bias,
                "opportunity_score": round(self.opportunity_score, 2),
                "rationale": self.rationale}


class BullBearScreener(BaseAgent):
    """Ranks a symbol as a bullish or bearish opportunity."""

    name = "bull_bear_screener"
    role = "screener"

    async def inspect(self, bundle: AnalysisBundle) -> AgentReport:
        ta = bundle.ta
        mc = bundle.montecarlo
        if (ta is None or not ta.ok) and (mc is None or not mc.ok):
            return AgentReport(agent=self.name, ok=False,
                               summary="no analysis to screen", error="missing_inputs")

        # TA contributes its signed score (-1..1) -> -60..+60.
        ta_component = (ta.score * 60.0) if (ta and ta.ok) else 0.0

        # Monte Carlo contributes net probability edge -> -40..+40.
        mc_component = 0.0
        if mc and mc.ok:
            mc_component = (mc.prob_up - mc.prob_down) / 100.0 * 40.0

        score = round(ta_component + mc_component, 2)
        if score >= 20:
            bias = "BULLISH"
        elif score <= -20:
            bias = "BEARISH"
        else:
            bias = "NEUTRAL"

        parts = []
        if ta and ta.ok:
            parts.append(f"TA {ta.signal} (score {ta.score:+.2f})")
        if mc and mc.ok:
            parts.append(f"MC P(up)={mc.prob_up:.0f}% P(down)={mc.prob_down:.0f}%")
        rationale = "Model indicates " + bias.lower() + " bias: " + "; ".join(parts)

        result = ScreenResult(symbol=bundle.symbol, bias=bias,
                              opportunity_score=score, rationale=rationale)
        return AgentReport(agent=self.name, ok=True, summary=rationale,
                           findings=[f"bias={bias}", f"score={score}"],
                           data={"screen": result.to_dict(),
                                 "ta_component": round(ta_component, 2),
                                 "mc_component": round(mc_component, 2)})
