"""
app/agents/debate/agents.py
===========================
BullAgent, BearAgent, BossJudgeAgent.

Evidence and confidence are derived deterministically from the AnalysisBundle
(TA signal, Monte Carlo odds, support/resistance, reward:risk). This makes
every case auditable and reproducible. No LLM, no fabrication.
"""
from __future__ import annotations

from typing import List, Optional

from app.agents.base import AnalysisBundle
from app.agents.debate.protocol import (
    BearCase,
    BullCase,
    DebateVerdict,
    EvidenceItem,
    JudgeRuling,
    RiskCriteria,
    Side,
)


def _rr(bundle: AnalysisBundle) -> Optional[float]:
    if bundle.risk and bundle.risk.reward_risk is not None:
        return bundle.risk.reward_risk
    risk = bundle.entry - bundle.stop
    reward = bundle.target - bundle.entry
    return round(reward / risk, 3) if risk > 0 else None


class BullAgent:
    """Argues FOR the long trade, citing bullish evidence + Monte Carlo odds."""

    name = "bull"

    def build_case(self, bundle: AnalysisBundle) -> BullCase:
        case = BullCase(symbol=bundle.symbol)
        ev: List[EvidenceItem] = []
        ta, mc = bundle.ta, bundle.montecarlo

        if ta and ta.ok:
            if ta.signal == "BUY":
                ev.append(EvidenceItem("ta_signal", ta.signal,
                          f"Technical signal is BUY (score {ta.score:+.2f}).",
                          Side.BULL, min(abs(ta.score), 1.0)))
            if ta.supertrend == "up":
                ev.append(EvidenceItem("supertrend", "up",
                          "Supertrend is positive.", Side.BULL, 0.5))
            if ta.rsi is not None and ta.rsi < 40:
                ev.append(EvidenceItem("rsi", ta.rsi,
                          f"RSI {ta.rsi:.0f} suggests oversold/rebound potential.",
                          Side.BULL, 0.4))
            if ta.patterns:
                bulls = [p for p in ta.patterns if p.direction == "bullish"]
                if bulls:
                    ev.append(EvidenceItem("pattern", bulls[0].name,
                              f"Bullish candlestick pattern: {bulls[0].name}.",
                              Side.BULL, bulls[0].strength))
            if ta.nearest_support is not None:
                ev.append(EvidenceItem("support", ta.nearest_support,
                          f"Price near support {ta.nearest_support}, limiting downside.",
                          Side.BULL, 0.4))

        if mc and mc.ok:
            ev.append(EvidenceItem("mc_prob_up", mc.prob_up,
                      f"Monte Carlo P(up)={mc.prob_up:.0f}% over {mc.horizon} steps.",
                      Side.BULL, mc.prob_up / 100.0))
            if mc.prob_hit_target is not None:
                ev.append(EvidenceItem("mc_hit_target", mc.prob_hit_target,
                          f"P(hit target before stop)={mc.prob_hit_target:.0f}%.",
                          Side.BULL, mc.prob_hit_target / 100.0))

        rr = _rr(bundle)
        if rr is not None and rr >= 1.0:
            ev.append(EvidenceItem("reward_risk", rr,
                      f"Reward:risk favourable at {rr:.2f}.", Side.BULL, 0.5))

        f = bundle.fundamental
        if f is not None and getattr(f, "ok", False) and f.bias == "BULLISH":
            ev.append(EvidenceItem("fundamental", f.score,
                      f"Fundamentals are bullish (score {f.score:+.2f}): "
                      + "; ".join(f.signals[:2]), Side.BULL, min(abs(f.score), 1.0)))

        n = bundle.news
        if n is not None and getattr(n, "ok", False) and n.bias == "BULLISH":
            ev.append(EvidenceItem("news", n.sentiment_score,
                      f"News sentiment is bullish ({n.scored_count} headlines, "
                      f"weak signal).", Side.BULL, n.confidence))

        case.evidence = ev
        mc_up = (mc.prob_up / 100.0) if (mc and mc.ok) else 0.5
        avg_w = (sum(e.weight for e in ev) / len(ev)) if ev else 0.0
        case.confidence = round(min(0.5 * mc_up + 0.5 * avg_w, 0.95), 3)
        case.thesis = ("Model indicates a bullish case for " + bundle.symbol
                       + f" at {case.confidence:.0%} weighted confidence: "
                       + "; ".join(e.claim for e in ev) if ev
                       else "Model indicates no bullish evidence.")
        case.metadata = {"reward_risk": rr}
        return case


class BearAgent:
    """Argues AGAINST the long trade, citing risks + weak evidence."""

    name = "bear"

    def build_case(self, bundle: AnalysisBundle) -> BearCase:
        case = BearCase(symbol=bundle.symbol)
        ev: List[EvidenceItem] = []
        ta, mc = bundle.ta, bundle.montecarlo

        if ta and ta.ok:
            if ta.signal == "SELL":
                ev.append(EvidenceItem("ta_signal", ta.signal,
                          f"Technical signal is SELL (score {ta.score:+.2f}).",
                          Side.BEAR, min(abs(ta.score), 1.0)))
            if ta.supertrend == "down":
                ev.append(EvidenceItem("supertrend", "down",
                          "Supertrend is negative.", Side.BEAR, 0.5))
            if ta.rsi is not None and ta.rsi > 70:
                ev.append(EvidenceItem("rsi", ta.rsi,
                          f"RSI {ta.rsi:.0f} suggests overbought/pullback risk.",
                          Side.BEAR, 0.45))
            if ta.patterns:
                bears = [p for p in ta.patterns if p.direction == "bearish"]
                if bears:
                    ev.append(EvidenceItem("pattern", bears[0].name,
                              f"Bearish candlestick pattern: {bears[0].name}.",
                              Side.BEAR, bears[0].strength))
            if ta.nearest_resistance is not None:
                ev.append(EvidenceItem("resistance", ta.nearest_resistance,
                          f"Overhead resistance at {ta.nearest_resistance} caps upside.",
                          Side.BEAR, 0.4))

        if mc and mc.ok:
            ev.append(EvidenceItem("mc_prob_down", mc.prob_down,
                      f"Monte Carlo P(down)={mc.prob_down:.0f}% over {mc.horizon} steps.",
                      Side.BEAR, mc.prob_down / 100.0))
            if mc.prob_hit_stop is not None:
                ev.append(EvidenceItem("mc_hit_stop", mc.prob_hit_stop,
                          f"P(hit stop before target)={mc.prob_hit_stop:.0f}%.",
                          Side.BEAR, mc.prob_hit_stop / 100.0))
            if mc.expected_return_pct < 0:
                ev.append(EvidenceItem("mc_expected_return", mc.expected_return_pct,
                          f"Expected return is negative ({mc.expected_return_pct:.2f}%).",
                          Side.BEAR, 0.5))

        if bundle.risk and bundle.risk.max_drawdown_pct and bundle.risk.max_drawdown_pct > 25:
            ev.append(EvidenceItem("max_drawdown", bundle.risk.max_drawdown_pct,
                      f"Historical max drawdown is high ({bundle.risk.max_drawdown_pct:.0f}%).",
                      Side.BEAR, 0.4))

        rr = _rr(bundle)
        if rr is not None and rr < 1.5:
            ev.append(EvidenceItem("reward_risk", rr,
                      f"Reward:risk unattractive at {rr:.2f}.", Side.BEAR, 0.5))

        f = bundle.fundamental
        if f is not None and getattr(f, "ok", False) and f.bias == "BEARISH":
            ev.append(EvidenceItem("fundamental", f.score,
                      f"Fundamentals are bearish (score {f.score:+.2f}): "
                      + "; ".join(f.signals[:2]), Side.BEAR, min(abs(f.score), 1.0)))

        n = bundle.news
        if n is not None and getattr(n, "ok", False) and n.bias == "BEARISH":
            ev.append(EvidenceItem("news", n.sentiment_score,
                      f"News sentiment is bearish ({n.scored_count} headlines, "
                      f"weak signal).", Side.BEAR, n.confidence))

        case.evidence = ev
        mc_down = (mc.prob_down / 100.0) if (mc and mc.ok) else 0.5
        avg_w = (sum(e.weight for e in ev) / len(ev)) if ev else 0.0
        case.confidence = round(min(0.5 * mc_down + 0.5 * avg_w, 0.95), 3)
        case.thesis = ("Model indicates a bearish/risk case for " + bundle.symbol
                       + f" at {case.confidence:.0%} weighted confidence: "
                       + "; ".join(e.claim for e in ev) if ev
                       else "Model indicates no bearish evidence.")
        case.metadata = {"reward_risk": rr}
        return case


class BossJudgeAgent:
    """Weighs both cases against RiskCriteria and issues a ruling."""

    name = "boss_judge"

    def __init__(self, criteria: Optional[RiskCriteria] = None) -> None:
        self.criteria = criteria or RiskCriteria()

    def rule(self, bundle: AnalysisBundle, bull: BullCase, bear: BearCase,
             round_index: int = 0, data_ok: bool = True) -> JudgeRuling:
        c = self.criteria
        net_edge = round(bull.confidence - bear.confidence, 3)
        rr = _rr(bundle)
        checks = {"net_edge": net_edge, "min_net_edge": c.min_net_edge,
                  "reward_risk": rr, "min_reward_risk": c.min_reward_risk,
                  "bull_evidence": len(bull.evidence),
                  "bear_evidence": len(bear.evidence), "data_ok": data_ok}

        if c.block_on_data_problem and not data_ok:
            return JudgeRuling(DebateVerdict.REJECT, bundle.symbol,
                               "Data quality failed validation; rejecting on unreliable basis.",
                               net_edge, 0.6, criteria_checked=checks, round_index=round_index)

        underevidenced = (len(bull.evidence) < c.min_evidence_items
                          or len(bear.evidence) < c.min_evidence_items)
        if underevidenced:
            missing = []
            if len(bull.evidence) < c.min_evidence_items:
                missing.append(f"Bull under-evidenced ({len(bull.evidence)}/{c.min_evidence_items}).")
            if len(bear.evidence) < c.min_evidence_items:
                missing.append(f"Bear under-evidenced ({len(bear.evidence)}/{c.min_evidence_items}).")
            if round_index == 0:
                return JudgeRuling(DebateVerdict.NEEDS_PROOF, bundle.symbol,
                                   "Insufficient evidence from at least one side.",
                                   net_edge, 0.3, clarifications=missing,
                                   criteria_checked=checks, round_index=round_index)
            return JudgeRuling(DebateVerdict.ABSTAIN, bundle.symbol,
                               "Evidence remained insufficient; standing aside.",
                               net_edge, 0.4, clarifications=missing,
                               criteria_checked=checks, round_index=round_index)

        if rr is not None and rr < c.min_reward_risk:
            return JudgeRuling(DebateVerdict.REJECT, bundle.symbol,
                               f"Reward:risk {rr:.2f} below required {c.min_reward_risk:.2f}.",
                               net_edge, 0.6, criteria_checked=checks, round_index=round_index)

        if net_edge >= c.min_net_edge:
            return JudgeRuling(DebateVerdict.APPROVE, bundle.symbol,
                               f"Model indicates net bullish edge {net_edge:+.0%} with acceptable reward:risk.",
                               net_edge, round(min(bull.confidence, 0.9), 3),
                               criteria_checked=checks, round_index=round_index)
        if net_edge <= -c.min_net_edge:
            return JudgeRuling(DebateVerdict.REJECT, bundle.symbol,
                               f"Model indicates net bearish edge {net_edge:+.0%}; rejecting the long.",
                               net_edge, round(min(bear.confidence, 0.9), 3),
                               criteria_checked=checks, round_index=round_index)

        return JudgeRuling(DebateVerdict.ABSTAIN, bundle.symbol,
                           f"Net edge {net_edge:+.0%} within neutral band; no clear edge, standing aside.",
                           net_edge, 0.5, criteria_checked=checks, round_index=round_index)
