"""
app/ai/agents/debate/orchestrator.py
=====================================
DebateOrchestrator -- runs the Bull/Bear/Boss-Judge debate protocol.

Workflow
--------
  1. Attach a collaboration bus to the context.
  2. Bull and Bear build their cases (concurrently -- they are independent).
  3. Boss Judge rules. If the verdict is NEEDS_PROOF, the orchestrator
     feeds the judge's clarification questions back to the agents and runs
     another round, up to max_rounds.
  4. Returns a DebateResult with the full transcript and final verdict.

Honesty
-------
  The orchestrator never forces an APPROVE. ABSTAIN and REJECT are
  first-class, valid outcomes. No "100% accuracy" anywhere.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

from app.ai.agents.collaboration import CollaborationContext
from app.ai.agents.debate.agents import BearAgent, BossJudgeAgent, BullAgent
from app.ai.agents.debate.protocol import (
    BearCase,
    BullCase,
    DebateResult,
    DebateVerdict,
    RiskCriteria,
)
from app.ai.runtime.context import ExecutionContext
from app.ai.runtime.llm_gateway import LLMGateway

logger = logging.getLogger(__name__)


class DebateOrchestrator:
    """
    Coordinates the three debate agents. Stateless between runs --
    one run() call == one debate.
    """

    def __init__(
        self,
        gateway: Optional[LLMGateway] = None,
        criteria: Optional[RiskCriteria] = None,
        max_rounds: int = 2,
    ) -> None:
        self._gateway = gateway
        self._criteria = criteria or RiskCriteria()
        self._max_rounds = max(1, max_rounds)
        self._bull = BullAgent(gateway=gateway)
        self._bear = BearAgent(gateway=gateway)
        self._judge = BossJudgeAgent(gateway=gateway, criteria=self._criteria)

    async def run(self, context: ExecutionContext) -> DebateResult:
        """
        Run the full debate. Never raises -- returns a DebateResult with
        verdict=ABSTAIN and an error string on any unexpected failure.
        """
        start = time.monotonic()
        symbol = context.metadata.get("symbol", "")
        result = DebateResult(symbol=symbol, verdict=DebateVerdict.ABSTAIN)

        try:
            CollaborationContext.attach(context)

            bull_case: Optional[BullCase] = None
            bear_case: Optional[BearCase] = None

            for round_index in range(self._max_rounds):
                context.metadata["_round_index"] = round_index

                # Bull and Bear are independent -> build concurrently.
                bull_res, bear_res = await asyncio.gather(
                    self._bull.execute(context),
                    self._bear.execute(context),
                )
                bull_case = bull_res.metadata.get("bull_case") or BullCase(symbol=symbol)
                bear_case = bear_res.metadata.get("bear_case") or BearCase(symbol=symbol)

                context.metadata["_bull_case"] = bull_case
                context.metadata["_bear_case"] = bear_case

                ruling = self._judge.rule(bull_case, bear_case, round_index=round_index)
                result.rounds.append(ruling)

                if ruling.is_final:
                    result.verdict = ruling.verdict
                    result.final_ruling = ruling
                    break

                # NEEDS_PROOF: last round? -> abstain honestly rather than loop forever.
                if round_index == self._max_rounds - 1:
                    result.verdict = DebateVerdict.ABSTAIN
                    result.final_ruling = ruling
                    result.final_ruling.verdict = DebateVerdict.ABSTAIN
                    result.final_ruling.rationale = (
                        "Clarifications remained unmet after max rounds; abstaining."
                    )

            result.bull_case = bull_case
            result.bear_case = bear_case

        except Exception as exc:
            logger.debug("DebateOrchestrator.run failed: %s", exc)
            result.verdict = DebateVerdict.ABSTAIN
            result.error = str(exc)
        finally:
            result.elapsed_ms = round((time.monotonic() - start) * 1000, 3)
            context.metadata.pop("_round_index", None)

        return result
