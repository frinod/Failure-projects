"""
app/agents/debate/orchestrator.py
=================================
DebateOrchestrator -- runs the Bull/Bear/Boss-Judge protocol over an
AnalysisBundle, including the judge's inquiry/clarification loop.

Workflow:
  1. Run the data-quality validator to establish whether inputs are reliable.
  2. Bull and Bear build their cases from the bundle.
  3. Boss Judge rules. On NEEDS_PROOF, loop up to max_rounds, then ABSTAIN.
"""
from __future__ import annotations

import time
from typing import Optional

from app.agents.base import AnalysisBundle
from app.agents.debate.agents import BearAgent, BossJudgeAgent, BullAgent
from app.agents.debate.protocol import DebateResult, DebateVerdict, RiskCriteria
from app.agents.validators import DataQualityValidator


class DebateOrchestrator:
    def __init__(self, criteria: Optional[RiskCriteria] = None,
                 max_rounds: int = 2) -> None:
        self.criteria = criteria or RiskCriteria()
        self.max_rounds = max(1, max_rounds)
        self.bull = BullAgent()
        self.bear = BearAgent()
        self.judge = BossJudgeAgent(criteria=self.criteria)

    async def run(self, bundle: AnalysisBundle) -> DebateResult:
        start = time.monotonic()
        result = DebateResult(symbol=bundle.symbol, verdict=DebateVerdict.ABSTAIN)
        try:
            dq = await DataQualityValidator().run(bundle)
            data_ok = dq.ok

            from app.agents.activity import record
            bull_case = bear_case = None
            for round_index in range(self.max_rounds):
                record("bull", "debating")
                bull_case = self.bull.build_case(bundle)
                record("bear", "debating")
                bear_case = self.bear.build_case(bundle)
                record("judge", "auditing")
                ruling = self.judge.rule(bundle, bull_case, bear_case,
                                         round_index=round_index, data_ok=data_ok)
                result.rounds.append(ruling)
                if ruling.is_final:
                    result.verdict = ruling.verdict
                    result.final_ruling = ruling
                    break
                if round_index == self.max_rounds - 1:
                    result.verdict = DebateVerdict.ABSTAIN
                    result.final_ruling = ruling
                    result.final_ruling.verdict = DebateVerdict.ABSTAIN
                    result.final_ruling.rationale = (
                        "Clarifications unmet after max rounds; abstaining.")

            result.bull_case = bull_case
            result.bear_case = bear_case
            record("bull", "idle")
            record("bear", "idle")
            record("judge", "idle")
        except Exception as exc:  # noqa: BLE001
            result.verdict = DebateVerdict.ABSTAIN
            result.error = str(exc)
        finally:
            result.elapsed_ms = round((time.monotonic() - start) * 1000, 3)
        return result
