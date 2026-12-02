from __future__ import annotations

from jarvis.agents.base import IAgent


class AgentRegistry:
    def __init__(self) -> None:
        self._agents: dict[str, IAgent] = {}

    def register(self, agent: IAgent) -> None:
        self._agents[agent.id] = agent

    def get(self, agent_id: str) -> IAgent | None:
        return self._agents.get(agent_id)

    def find_capable(self, required_capabilities: list[str]) -> list[IAgent]:
        """Return agents that satisfy ALL required capabilities."""
        result = []
        for agent in self._agents.values():
            agent_caps = {c.id for c in agent.capabilities}
            if all(cap in agent_caps for cap in required_capabilities):
                result.append(agent)
        return result

    def all(self) -> list[IAgent]:
        return list(self._agents.values())
