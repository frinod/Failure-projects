"""
tests/phase8/test_debate.py
===========================
Unit tests for the Bull / Bear / Boss-Judge debate protocol.

No network, no API keys. The LLM narration is exercised with a stub
provider; the decision logic is deterministic and tested directly.

Honesty checks are first-class here: we assert that no output ever claims
"100% accuracy" and that ABSTAIN is a valid, reachable outcome.
"""
import pytest

from app.core.llm import LLMProvider, LLMResponse as CoreLLMResponse
from app.ai.runtime.llm_gateway import LLMGateway
from app.ai.runtime.context import ExecutionContext

from app.ai.agents.debate import (
    BullAgent,
    BearAgent,
    BossJudgeAgent,
    DebateOrchestrator,
    DebateVerdict,
    RiskCriteria,
)
from app.ai.prediction.forecasting import ForecastResult


# ── Stub LLM provider / gateway ───────────────────────────────────────────────

class _StubProvider(LLMProvider):
    """Returns a fixed, honest narrative. Records call count."""

    def __init__(self):
        self.call_count = 0

    async def generate(self, messages, **kwargs) -> CoreLLMResponse:
        self.call_count += 1
        return CoreLLMResponse(
            content="Model indicates a probability-weighted case based on the cited evidence.",
            model="stub",
            tokens_used=10,
        )

    async def stream(self, messages, **kwargs):
        yield "Model indicates ..."


def _stub_gateway() -> LLMGateway:
    gw = LLMGateway()
    gw.register("stub", _StubProvider(), priority=10, default=True)
    return gw


# ── Forecast fixtures ─────────────────────────────────────────────────────────

def _bullish_forecast() -> dict:
    return {
        "symbol": "RELIANCE",
        "forecast": {
            "direction": "UP", "confidence": 72, "prob_up": 72, "prob_down": 14,
            "prob_flat": 14, "current_price": 1400, "estimated_low": 1380,
            "estimated_target": 1460, "model": "XGBoost",
        },
        "regime": {"regime": "trending", "label": "Uptrend", "warning": None},
        "mtf": {"confluence": "aligned", "score": 0.8, "htf_signal": "BUY"},
        "context": {
            "overall_signal": "BUY", "ta_confidence": 68, "ta_score": 0.7,
            "trend": "up", "rsi": 38, "supertrend": "up",
            "nearest_support": 1385, "nearest_resistance": 1465,
        },
        "validation": {"wfv_accuracy": 61, "wfv_useful": True},
    }


def _bearish_forecast() -> dict:
    return {
        "symbol": "INFY",
        "forecast": {
            "direction": "DOWN", "confidence": 70, "prob_up": 15, "prob_down": 70,
            "prob_flat": 15, "current_price": 1500, "estimated_low": 1470,
            "estimated_target": 1485, "model": "XGBoost",
        },
        "regime": {"regime": "volatile", "label": "High Vol", "warning": "elevated volatility"},
        "mtf": {"confluence": "conflict", "score": -0.4, "htf_signal": "SELL"},
        "context": {
            "overall_signal": "SELL", "ta_confidence": 64, "ta_score": -0.6,
            "trend": "down", "rsi": 74, "supertrend": "down",
            "nearest_support": 1460, "nearest_resistance": 1520,
        },
        "validation": {"wfv_accuracy": 49, "wfv_useful": False},
    }


def _ctx(forecast: dict, symbol: str) -> ExecutionContext:
    ctx = ExecutionContext(user_input=f"debate {symbol}", intent_type="debate")
    ctx.metadata["symbol"] = symbol
    ctx.metadata["_forecast"] = forecast
    return ctx


# ── Evidence extraction (deterministic, no LLM) ───────────────────────────────

def test_bull_case_extracts_bullish_evidence():
    bull = BullAgent(gateway=None)
    case = bull.build_case(_ctx(_bullish_forecast(), "RELIANCE"))
    assert case.symbol == "RELIANCE"
    assert len(case.evidence) >= 3
    assert case.confidence > 0.5
    sources = {e.source for e in case.evidence}
    assert "prob_up" in sources
    assert "ta_signal" in sources   # BUY signal present


def test_bear_case_extracts_risk_evidence():
    bear = BearAgent(gateway=None)
    case = bear.build_case(_ctx(_bearish_forecast(), "INFY"))
    assert case.symbol == "INFY"
    assert len(case.evidence) >= 3
    sources = {e.source for e in case.evidence}
    assert "prob_down" in sources
    assert "regime_warning" in sources   # volatile regime flagged
    assert "wfv_accuracy" in sources     # weak validation flagged


def test_invalid_forecast_yields_zero_confidence_bull():
    bull = BullAgent(gateway=None)
    ctx = _ctx({"error": "model_unavailable"}, "XYZ")
    case = bull.build_case(ctx)
    assert case.confidence == 0.0
    assert not case.evidence  # nothing to cite


def test_invalid_forecast_makes_bear_cautious():
    bear = BearAgent(gateway=None)
    ctx = _ctx({"error": "model_unavailable"}, "XYZ")
    case = bear.build_case(ctx)
    # No valid forecast is itself a reason not to trade.
    assert case.confidence > 0.0
    assert len(case.evidence) == 1


# ── Judge rulings (deterministic) ─────────────────────────────────────────────

def test_judge_rejects_when_no_valid_forecast():
    judge = BossJudgeAgent()
    bull = BullAgent(gateway=None).build_case(_ctx({"error": "x"}, "XYZ"))
    bear = BearAgent(gateway=None).build_case(_ctx({"error": "x"}, "XYZ"))
    ruling = judge.rule(bull, bear, round_index=0)
    assert ruling.verdict == DebateVerdict.REJECT
    assert ruling.is_final


def test_judge_requests_proof_when_underevidenced_first_round():
    judge = BossJudgeAgent(criteria=RiskCriteria(min_evidence_items=99))
    bull = BullAgent(gateway=None).build_case(_ctx(_bullish_forecast(), "RELIANCE"))
    bear = BearAgent(gateway=None).build_case(_ctx(_bullish_forecast(), "RELIANCE"))
    ruling = judge.rule(bull, bear, round_index=0)
    assert ruling.verdict == DebateVerdict.NEEDS_PROOF
    assert not ruling.is_final
    assert ruling.clarifications


def test_judge_approves_clear_bull_edge():
    judge = BossJudgeAgent(criteria=RiskCriteria(min_evidence_items=1, min_reward_risk=1.0))
    bull = BullAgent(gateway=None).build_case(_ctx(_bullish_forecast(), "RELIANCE"))
    bear = BearAgent(gateway=None).build_case(_ctx(_bullish_forecast(), "RELIANCE"))
    ruling = judge.rule(bull, bear, round_index=1)
    assert ruling.verdict == DebateVerdict.APPROVE
    assert ruling.net_edge > 0


def test_judge_rejects_clear_bear_edge():
    judge = BossJudgeAgent(criteria=RiskCriteria(min_evidence_items=1, min_reward_risk=0.1))
    bull = BullAgent(gateway=None).build_case(_ctx(_bearish_forecast(), "INFY"))
    bear = BearAgent(gateway=None).build_case(_ctx(_bearish_forecast(), "INFY"))
    ruling = judge.rule(bull, bear, round_index=1)
    assert ruling.verdict == DebateVerdict.REJECT


# ── Orchestrator end-to-end ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_orchestrator_bullish_runs_to_final_verdict():
    orch = DebateOrchestrator(
        gateway=_stub_gateway(),
        criteria=RiskCriteria(min_evidence_items=1, min_reward_risk=1.0),
    )
    result = await orch.run(_ctx(_bullish_forecast(), "RELIANCE"))
    assert result.final_ruling is not None
    assert result.final_ruling.is_final
    assert result.bull_case is not None and result.bear_case is not None
    assert result.elapsed_ms >= 0
    assert result.verdict in (DebateVerdict.APPROVE, DebateVerdict.ABSTAIN, DebateVerdict.REJECT)


@pytest.mark.asyncio
async def test_orchestrator_never_raises_on_bad_input():
    orch = DebateOrchestrator(gateway=None)
    result = await orch.run(_ctx({"error": "boom"}, "XYZ"))
    # No valid forecast -> judge rejects; orchestrator returns cleanly.
    assert result.verdict == DebateVerdict.REJECT


@pytest.mark.asyncio
async def test_orchestrator_abstains_when_proof_unmet_after_max_rounds():
    # min_evidence_items impossibly high -> NEEDS_PROOF every round -> ABSTAIN.
    orch = DebateOrchestrator(
        gateway=None,
        criteria=RiskCriteria(min_evidence_items=99),
        max_rounds=2,
    )
    result = await orch.run(_ctx(_bullish_forecast(), "RELIANCE"))
    assert result.verdict == DebateVerdict.ABSTAIN
    assert len(result.rounds) == 2


# ── Honesty guarantees ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_no_output_claims_total_accuracy():
    orch = DebateOrchestrator(gateway=_stub_gateway(),
                              criteria=RiskCriteria(min_evidence_items=1))
    result = await orch.run(_ctx(_bullish_forecast(), "RELIANCE"))
    blob = str(result.to_dict()).lower()
    assert "100% accuracy" not in blob
    assert "guarantee" not in blob
    assert "certain" not in blob


def test_confidence_is_bounded_probability():
    bull = BullAgent(gateway=None).build_case(_ctx(_bullish_forecast(), "RELIANCE"))
    bear = BearAgent(gateway=None).build_case(_ctx(_bearish_forecast(), "INFY"))
    assert 0.0 <= bull.confidence <= 0.95
    assert 0.0 <= bear.confidence <= 0.95
