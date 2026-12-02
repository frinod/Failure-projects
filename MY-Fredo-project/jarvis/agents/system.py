from __future__ import annotations

import asyncio

from jarvis.agents.base import AgentResult, AgentTask
from jarvis.agents.registry import AgentRegistry
from jarvis.agents.supervisor import AgentSupervisor
from jarvis.kernel.logging import get_logger

logger = get_logger("agents.system")

_MAX_PARALLEL = 3


class AgentSystem:
    def __init__(self, registry: AgentRegistry) -> None:
        self._registry = registry
        self._supervisor = AgentSupervisor()

    async def delegate(self, task: AgentTask) -> AgentResult:
        """Delegate a task to the best capable agent."""
        candidates = self._registry.find_capable(task.required_capabilities)
        if not candidates:
            logger.warning("no_capable_agent", task=task.id,
                           required=task.required_capabilities)
            return AgentResult(
                task_id=task.id,
                success=False,
                output="",
                error=f"No agent available for capabilities: {task.required_capabilities}",
            )
        agent = candidates[0]
        logger.info("agent_delegating", agent=agent.id, task=task.id)
        return await self._supervisor.supervise(agent, task)

    async def delegate_parallel(
        self,
        tasks: list[AgentTask],
        max_parallel: int = _MAX_PARALLEL,
    ) -> list[AgentResult]:
        """Execute independent tasks in parallel, respecting max_parallel."""
        results: list[AgentResult] = []
        for i in range(0, len(tasks), max_parallel):
            batch = tasks[i : i + max_parallel]
            batch_results = await asyncio.gather(
                *[self.delegate(t) for t in batch],
                return_exceptions=False,
            )
            results.extend(batch_results)
        return results
