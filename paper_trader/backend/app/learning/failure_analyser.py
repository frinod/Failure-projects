"""
app/learning/failure_analyser.py
=================================
Deterministic failure analysis engine.

When a trade results in a loss, this engine investigates WHY by examining
the original analysis context and identifying which signals were wrong,
missing, or conflicting. It then generates specific improvement suggestions.

No LLM required — all logic is rule-based and auditable.
"""
from __future__ import annotations

from typing import List, Tuple

from app.learning.trade_journal import TradeRecord


# ── Failure reason detectors ─────────────────────────────────────────────────

def _check_ta_signal(rec: TradeRecord) -> List[str]:
    reasons = []
    if rec.ta_signal == "SELL" and rec.side == "buy":
        reasons.append("TA signal was SELL but a BUY trade was entered — signal ignored.")
    if rec.ta_score is not None and abs(rec.ta_score) < 0.2:
        reasons.append(f"TA score was weak ({rec.ta_score:+.2f}); signal lacked conviction.")
    return reasons


def _check_mc_probability(rec: TradeRecord) -> List[str]:
    reasons = []
    if rec.mc_prob_up is not None and rec.mc_prob_up < 50 and rec.side == "buy":
        reasons.append(
            f"Monte Carlo P(up)={rec.mc_prob_up:.0f}% was below 50% — "
            "model indicated unfavourable odds for a long trade."
        )
    return reasons


def _check_reward_risk(rec: TradeRecord) -> List[str]:
    reasons = []
    if rec.reward_risk is not None and rec.reward_risk < 1.5:
        reasons.append(
            f"Reward:risk was {rec.reward_risk:.2f} (below 1.5 minimum) — "
            "trade did not meet minimum risk criteria."
        )
    return reasons


def _check_stop_placement(rec: TradeRecord) -> List[str]:
    reasons = []
    if (rec.stop_price and rec.entry_price and rec.exit_price and
            rec.exit_price < rec.stop_price and rec.side == "buy"):
        gap_pct = abs(rec.entry_price - rec.stop_price) / rec.entry_price * 100
        if gap_pct > 5:
            reasons.append(
                f"Stop was placed {gap_pct:.1f}% below entry — "
                "stop may have been too wide, allowing excessive loss."
            )
        elif gap_pct < 0.5:
            reasons.append(
                f"Stop was only {gap_pct:.2f}% below entry — "
                "stop may have been too tight, triggering on normal volatility."
            )
    return reasons


def _check_fundamental_conflict(rec: TradeRecord) -> List[str]:
    reasons = []
    if rec.fundamental_bias == "BEARISH" and rec.side == "buy":
        reasons.append(
            "Fundamental analysis was BEARISH — trade went against the fundamental trend."
        )
    return reasons


def _check_news_conflict(rec: TradeRecord) -> List[str]:
    reasons = []
    if rec.news_bias == "BEARISH" and rec.side == "buy":
        reasons.append("News sentiment was BEARISH at entry — negative news environment ignored.")
    return reasons


def _check_debate_verdict(rec: TradeRecord) -> List[str]:
    reasons = []
    if rec.debate_verdict in ("reject", "abstain") and rec.side == "buy":
        reasons.append(
            f"Boss Judge verdict was {rec.debate_verdict.upper()} — "
            "trade was executed despite a non-APPROVE ruling."
        )
    if rec.net_edge is not None and rec.net_edge < 0.1:
        reasons.append(
            f"Net edge was only {rec.net_edge:+.2f} — "
            "Bull/Bear debate showed insufficient conviction."
        )
    return reasons


def _check_pnl_vs_target(rec: TradeRecord) -> List[str]:
    reasons = []
    if (rec.exit_price and rec.target_price and rec.side == "buy" and
            rec.exit_price < rec.target_price * 0.5):
        reasons.append(
            "Exit price was far below target — price moved strongly against the trade."
        )
    return reasons


# ── Improvement suggestion generator ─────────────────────────────────────────

def _generate_suggestions(reasons: List[str], rec: TradeRecord) -> List[str]:
    suggestions = []
    reason_text = " ".join(reasons).lower()

    if "ta score was weak" in reason_text or "signal lacked conviction" in reason_text:
        suggestions.append(
            "Increase minimum TA score threshold (min_score) to filter out weak signals."
        )
    if "monte carlo" in reason_text and "unfavourable" in reason_text:
        suggestions.append(
            "Add a rule: only enter BUY trades when Monte Carlo P(up) >= 55%."
        )
    if "reward:risk" in reason_text:
        suggestions.append(
            "Enforce minimum reward:risk of 2.0 (currently 1.5) to improve expectancy."
        )
    if "stop may have been too wide" in reason_text:
        suggestions.append(
            "Reduce ATR stop multiplier to tighten stop placement."
        )
    if "stop may have been too tight" in reason_text:
        suggestions.append(
            "Increase ATR stop multiplier to give the trade more breathing room."
        )
    if "fundamental" in reason_text and "bearish" in reason_text:
        suggestions.append(
            "Add a filter: block BUY trades when fundamental bias is BEARISH."
        )
    if "news sentiment" in reason_text:
        suggestions.append(
            "Add a filter: block BUY trades when news sentiment is BEARISH."
        )
    if "boss judge verdict" in reason_text:
        suggestions.append(
            "Enforce strict rule: only execute trades with APPROVE verdict from Boss Judge."
        )
    if "net edge" in reason_text and "insufficient" in reason_text:
        suggestions.append(
            "Increase minimum net edge threshold from 0.15 to 0.25 in RiskCriteria."
        )
    if not suggestions:
        suggestions.append(
            "Review market conditions at entry time — loss may be due to unexpected "
            "market event rather than a systematic strategy error."
        )
    return suggestions


# ── Public API ────────────────────────────────────────────────────────────────

def analyse_failure(rec: TradeRecord) -> Tuple[List[str], List[str]]:
    """
    Analyse a losing trade record. Returns (failure_reasons, improvement_suggestions).
    Deterministic, auditable, no LLM.
    """
    if rec.outcome != "loss":
        return [], []

    reasons: List[str] = []
    reasons += _check_ta_signal(rec)
    reasons += _check_mc_probability(rec)
    reasons += _check_reward_risk(rec)
    reasons += _check_stop_placement(rec)
    reasons += _check_fundamental_conflict(rec)
    reasons += _check_news_conflict(rec)
    reasons += _check_debate_verdict(rec)
    reasons += _check_pnl_vs_target(rec)

    if not reasons:
        reasons.append(
            "No systematic error detected — loss appears to be within normal "
            "market randomness. Monitor for repeated patterns."
        )

    suggestions = _generate_suggestions(reasons, rec)
    return reasons, suggestions
