from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentCapability:
    id: str
    description: str


@dataclass
class AgentTask:
    id: str
    description: str
    required_capabilities: list[str]
    inputs: dict[str, Any] = field(default_factory=dict)
    context: str = ""          # serialised context string passed from Brain
    timeout_seconds: int = 120


@dataclass
class AgentResult:
    task_id: str
    success: bool
    output: str
    error: str = ""
    tools_used: list[str] = field(default_factory=list)
    duration_ms: int = 0


class IAgent(ABC):
    @property
    @abstractmethod
    def id(self) -> str: ...

    @property
    @abstractmethod
    def capabilities(self) -> list[AgentCapability]: ...

    @abstractmethod
    async def execute(self, task: AgentTask) -> AgentResult: ...

    def cancel(self) -> None:
        """Optional — override for long-running agents."""
