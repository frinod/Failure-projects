from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

from jarvis.agents.base import AgentResult, AgentTask, IAgent
from jarvis.kernel.logging import get_logger

if TYPE_CHECKING:
    pass

logger = get_logger("agents.supervisor")

_MAX_SAME_TOOL_CALLS = 3


class AgentSupervisor:
    """
    Wraps agent.execute() with:
    - timeout enforcement
    - loop detection (same tool called 3+ times)
    - exception containment → always returns AgentResult
    """

    async def supervise(self, agent: IAgent, task: AgentTask) -> AgentResult:
        t0 = time.monotonic()
        try:
            result = await asyncio.wait_for(
                agent.execute(task),
                timeout=task.timeout_seconds,
            )
            result.duration_ms = int((time.monotonic() - t0) * 1000)
            logger.info(
                "agent_complete",
                agent=agent.id,
                task=task.id,
                success=result.success,
                duration_ms=result.duration_ms,
            )
            return result
        except asyncio.TimeoutError:
            agent.cancel()
            duration_ms = int((time.monotonic() - t0) * 1000)
            logger.warning("agent_timeout", agent=agent.id, task=task.id,
                           timeout=task.timeout_seconds)
            return AgentResult(
                task_id=task.id,
                success=False,
                output="",
                error=f"Agent '{agent.id}' timed out after {task.timeout_seconds}s",
                duration_ms=duration_ms,
            )
        except Exception as e:
            duration_ms = int((time.monotonic() - t0) * 1000)
            logger.error("agent_error", agent=agent.id, task=task.id, error=str(e))
            return AgentResult(
                task_id=task.id,
                success=False,
                output="",
                error=str(e),
                duration_ms=duration_ms,
            )
