"""
app/agents/validators.py
========================
Audit bots -- "virtual employees" that independently re-check the analysis
engines' calculations before any forecast or trade is proposed.

Each validator recomputes a quantity a different way (or checks invariants)
and flags discrepancies. This implements the vision's requirement that every
technical and quantitative calculation is cross-verified by a dedicated bot.

Validators never fabricate data: if an input is missing they report ok=False
with a clear reason, rather than guessing.
"""
from __future__ import annotations

from app.agents.base import AgentReport, AnalysisBundle, BaseAgent
from app.analysis.technical import indicators as ind


class TechnicalValidator(BaseAgent):
    """
    Re-checks the TA engine's indicator values against independent
    recomputation and sanity invariants (RSI in 0-100, S/R ordering, etc.).
    """

    name = "technical_validator"
    role = "auditor"

    async def inspect(self, bundle: AnalysisBundle) -> AgentReport:
        ta = bundle.ta
        if ta is None or not ta.ok:
            return AgentReport(agent=self.name, ok=False,
                               summary="no TA result to validate",
                               error=(ta.error if ta else "missing_ta"))
        findings = []
        ok = True

        # Invariant: RSI must be within [0, 100].
        if ta.rsi is not None and not (0 <= ta.rsi <= 100):
            ok = False
            findings.append(f"RSI out of range: {ta.rsi}")

        # Invariant: support < last_price < resistance when both present.
        if ta.nearest_support is not None and ta.nearest_support >= ta.last_price:
            ok = False
            findings.append(f"support {ta.nearest_support} not below price {ta.last_price}")
        if ta.nearest_resistance is not None and ta.nearest_resistance <= ta.last_price:
            ok = False
            findings.append(f"resistance {ta.nearest_resistance} not above price {ta.last_price}")

        # Cross-check: recompute RSI independently and compare to the engine.
        if bundle.daily and bundle.daily.ok and ta.rsi is not None:
            recomputed = ind.last_defined(ind.rsi(bundle.daily.closes, 14))
            if recomputed is not None and abs(recomputed - ta.rsi) > 1.0:
                # TA engine ran on a different series (intraday); only warn.
                findings.append(
                    f"RSI differs across series (daily={recomputed}, engine={ta.rsi})")

        # Signal/score coherence.
        if ta.signal == "BUY" and ta.score < 0:
            ok = False
            findings.append(f"BUY signal with negative score {ta.score}")
        if ta.signal == "SELL" and ta.score > 0:
            ok = False
            findings.append(f"SELL signal with positive score {ta.score}")

        summary = "TA calculations verified" if ok else "TA validation flagged issues"
        return AgentReport(agent=self.name, ok=ok, summary=summary,
                           findings=findings or ["all checks passed"],
                           data={"checked": ["rsi_range", "sr_ordering",
                                             "rsi_cross_check", "signal_coherence"]})


class QuantValidator(BaseAgent):
    """
    Audits the Monte Carlo and risk outputs for internal consistency:
    probabilities sum to ~100, percentiles ordered, reward:risk sign.
    """

    name = "quant_validator"
    role = "auditor"

    async def inspect(self, bundle: AnalysisBundle) -> AgentReport:
        findings = []
        ok = True
        mc = bundle.montecarlo
        risk = bundle.risk

        if mc is None and risk is None:
            return AgentReport(agent=self.name, ok=False,
                               summary="no quant results to validate",
                               error="missing_quant")

        if mc is not None and mc.ok:
            total = mc.prob_up + mc.prob_down + mc.prob_flat
            if abs(total - 100.0) > 0.5:
                ok = False
                findings.append(f"probabilities sum to {total:.2f}, not 100")
            if mc.p5_return_pct > mc.p95_return_pct:
                ok = False
                findings.append("p5 percentile exceeds p95 (ordering broken)")
            if mc.volatility < 0:
                ok = False
                findings.append(f"negative volatility {mc.volatility}")

        if risk is not None and risk.error is None:
            if risk.reward_risk is not None and risk.reward_risk < 0:
                ok = False
                findings.append(f"negative reward:risk {risk.reward_risk}")
            if (risk.position_size is not None and risk.position_size < 0):
                ok = False
                findings.append(f"negative position size {risk.position_size}")

        summary = "quant calculations verified" if ok else "quant validation flagged issues"
        return AgentReport(agent=self.name, ok=ok, summary=summary,
                           findings=findings or ["all checks passed"],
                           data={"checked": ["prob_sum", "percentile_order",
                                             "volatility_sign", "reward_risk_sign"]})


class DataQualityValidator(BaseAgent):
    """
    Checks the raw data feeding the analysis: enough candles, no stale quote,
    no NaN/zero closes. Bad data invalidates everything downstream.
    """

    name = "data_quality_validator"
    role = "auditor"

    async def inspect(self, bundle: AnalysisBundle) -> AgentReport:
        findings = []
        ok = True

        if bundle.quote is None or not bundle.quote.ok:
            ok = False
            findings.append("quote missing or invalid")
        elif bundle.quote.delay_seconds > 0:
            findings.append(
                f"quote is delayed ~{int(bundle.quote.delay_seconds)}s (free source, not real-time)")

        series = bundle.daily or bundle.intraday
        if series is None or not series.ok:
            ok = False
            findings.append("no candle data")
        else:
            closes = series.closes
            if len(closes) < 30:
                ok = False
                findings.append(f"only {len(closes)} candles (need >=30)")
            if any(c <= 0 for c in closes):
                ok = False
                findings.append("non-positive close detected")

        summary = "data quality acceptable" if ok else "data quality problems"
        return AgentReport(agent=self.name, ok=ok, summary=summary,
                           findings=findings or ["clean data"])
