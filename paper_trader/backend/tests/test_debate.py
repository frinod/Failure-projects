"""Tests for the Bull/Bear/Boss-Judge debate protocol using synthetic bundles."""
import pytest

from app.agents.base import AnalysisBundle
from app.agents.debate import (
    BearAgent,
    BossJudgeAgent,
    BullAgent,
    DebateOrchestrator,
    DebateVerdict,
    RiskCriteria,
)
from app.analysis.quant.montecarlo import MonteCarloResult
from app.analysis.quant.risk import RiskAssessment
from app.analysis.technical.engine import TAResult
from app.connectors.base import Quote
from tests.conftest import make_series, trending_closes


def _bundle(signal, score, prob_up, prob_down, rr=2.0, data_ok=True):
    """Build a synthetic bundle with controllable TA/MC to drive verdicts."""
    series = make_series(trending_closes())
    quote = Quote(symbol="T", price=100.0, previous_close=99.0, source="synthetic")
    if not data_ok:
        quote = Quote(symbol="T", price=0.0, source="synthetic", error="no_price")
    ta = TAResult(symbol="T", interval="5m", signal=signal, score=score,
                  confidence=abs(score) * 100, last_price=100.0, rsi=50.0,
                  supertrend="up" if score > 0 else "down",
                  nearest_support=98.0, nearest_resistance=102.0)
    mc = MonteCarloResult(symbol="T", horizon=30, paths=1000,
                          prob_up=prob_up, prob_down=prob_down,
                          prob_flat=100 - prob_up - prob_down,
                          expected_return_pct=(prob_up - prob_down) / 20,
                          prob_hit_target=prob_up, prob_hit_stop=prob_down)
    rk = RiskAssessment(reward_risk=rr, max_drawdown_pct=15.0)
    entry, stop, target = 100.0, 95.0, 100.0 + 5.0 * rr
    return AnalysisBundle(symbol="T", quote=quote, daily=series, intraday=series,
                          ta=ta, montecarlo=mc, risk=rk,
                          entry=entry, stop=stop, target=target)


def test_bull_case_has_evidence_in_bullish_setup():
    b = _bundle("BUY", 0.7, 70, 15)
    case = BullAgent().build_case(b)
    assert len(case.evidence) >= 3
    assert case.confidence > 0.5


def test_bear_case_has_evidence_in_bearish_setup():
    b = _bundle("SELL", -0.7, 15, 70)
    case = BearAgent().build_case(b)
    assert len(case.evidence) >= 3
    assert case.confidence > 0.5


async def test_debate_approves_strong_bull():
    b = _bundle("BUY", 0.8, 80, 10, rr=2.0)
    result = await DebateOrchestrator(
        criteria=RiskCriteria(min_evidence_items=1, min_reward_risk=1.5)).run(b)
    assert result.verdict == DebateVerdict.APPROVE
    assert result.approved


async def test_debate_rejects_strong_bear():
    b = _bundle("SELL", -0.8, 10, 80, rr=2.0)
    result = await DebateOrchestrator(
        criteria=RiskCriteria(min_evidence_items=1, min_reward_risk=1.5)).run(b)
    assert result.verdict == DebateVerdict.REJECT


async def test_debate_abstains_on_balanced():
    b = _bundle("HOLD", 0.0, 50, 50, rr=2.0)
    result = await DebateOrchestrator(
        criteria=RiskCriteria(min_evidence_items=1, min_reward_risk=1.5)).run(b)
    assert result.verdict == DebateVerdict.ABSTAIN


async def test_debate_rejects_bad_reward_risk():
    b = _bundle("BUY", 0.8, 80, 10, rr=0.8)   # rr below 1.5
    result = await DebateOrchestrator(
        criteria=RiskCriteria(min_evidence_items=1, min_reward_risk=1.5)).run(b)
    assert result.verdict == DebateVerdict.REJECT


async def test_debate_needs_proof_then_abstains_when_underevidenced():
    b = _bundle("BUY", 0.8, 80, 10)
    result = await DebateOrchestrator(
        criteria=RiskCriteria(min_evidence_items=99), max_rounds=2).run(b)
    assert result.verdict == DebateVerdict.ABSTAIN
    assert len(result.rounds) == 2
    assert result.rounds[0].verdict == DebateVerdict.NEEDS_PROOF


async def test_debate_rejects_on_data_problem():
    b = _bundle("BUY", 0.8, 80, 10, data_ok=False)
    result = await DebateOrchestrator(
        criteria=RiskCriteria(min_evidence_items=1)).run(b)
    assert result.verdict == DebateVerdict.REJECT


def test_no_output_claims_certainty():
    b = _bundle("BUY", 0.8, 80, 10)
    case = BullAgent().build_case(b)
    blob = case.thesis.lower()
    assert "100%" not in blob and "guarantee" not in blob and "certain" not in blob
