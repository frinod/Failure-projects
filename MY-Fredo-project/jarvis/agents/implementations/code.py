from __future__ import annotations

from typing import TYPE_CHECKING

from jarvis.agents.base import AgentCapability, AgentResult, AgentTask, IAgent
from jarvis.kernel.logging import get_logger
from jarvis.providers.base import ProviderMessage, ProviderRequest

if TYPE_CHECKING:
    from jarvis.providers.gateway import ProviderGateway

logger = get_logger("agents.code")

_CAPABILITIES = [
    AgentCapability("code_writing", "Write code in any language"),
    AgentCapability("code_review", "Review code for bugs, style, and security issues"),
    AgentCapability("code_explanation", "Explain what code does in plain language"),
    AgentCapability("debugging", "Identify and fix bugs in code"),
]

_SYSTEM = (
    "You are a code specialist. You write clean, correct, well-structured code. "
    "You explain your reasoning briefly. You do not add unnecessary boilerplate. "
    "When reviewing, you identify real issues — not style preferences. "
    "When debugging, you identify the root cause before proposing a fix."
)


class CodeAgent(IAgent):
    def __init__(self, gateway: "ProviderGateway") -> None:
        self._gateway = gateway

    @property
    def id(self) -> str:
        return "code"

    @property
    def capabilities(self) -> list[AgentCapability]:
        return _CAPABILITIES

    async def execute(self, task: AgentTask) -> AgentResult:
        user_content = task.description
        if task.context:
            user_content = f"{task.description}\n\nContext:\n{task.context}"

        messages = [
            ProviderMessage(role="system", content=_SYSTEM),
            ProviderMessage(role="user", content=user_content),
        ]
        try:
            request = ProviderRequest(messages=messages, stream=False)
            response = await self._gateway.complete(request)
            return AgentResult(
                task_id=task.id,
                success=True,
                output=response.content,
                tools_used=[],
            )
        except Exception as e:
            logger.error("code_agent_failed", error=str(e))
            return AgentResult(
                task_id=task.id,
                success=False,
                output="",
                error=str(e),
            )
