from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from jarvis.agents.base import AgentCapability, AgentResult, AgentTask, IAgent
from jarvis.kernel.logging import get_logger
from jarvis.providers.base import ProviderMessage, ProviderRequest

if TYPE_CHECKING:
    from jarvis.providers.gateway import ProviderGateway
    from jarvis.tools.executor import ToolExecutor

logger = get_logger("agents.research")

_CAPABILITIES = [
    AgentCapability("web_research", "Search the web for information"),
    AgentCapability("fact_synthesis", "Synthesise facts from multiple sources into a report"),
    AgentCapability("document_reading", "Read and summarise web pages"),
]

_SYSTEM = (
    "You are a research specialist. Given a research question, you search the web, "
    "read relevant pages, and produce a concise, factual report. "
    "Cite sources where possible. Be direct and structured."
)


class ResearchAgent(IAgent):
    def __init__(self, gateway: "ProviderGateway", tool_executor: "ToolExecutor") -> None:
        self._gateway = gateway
        self._tool_executor = tool_executor

    @property
    def id(self) -> str:
        return "research"

    @property
    def capabilities(self) -> list[AgentCapability]:
        return _CAPABILITIES

    async def execute(self, task: AgentTask) -> AgentResult:
        tools_used: list[str] = []

        # Step 1: web search
        search_result = await self._tool_executor.execute(
            "web_search", {"query": task.description}
        )
        tools_used.append("web_search")

        # Keep search results short — they're mostly snippets anyway
        search_text = (search_result.output if search_result.success else "(search failed)")[:1500]

        # Step 2: fetch top result if URL present
        fetch_text = ""
        if search_result.success:
            import re
            urls = re.findall(r"https?://[^\s\)\"']+", search_result.output)
            if urls:
                fetch_result = await self._tool_executor.execute(
                    "http_fetch", {"url": urls[0]}
                )
                tools_used.append("http_fetch")
                if fetch_result.success:
                    # 1500 chars for fetch + 1500 for search + ~500 overhead = ~3500 chars < 5000 tokens
                    fetch_text = fetch_result.output[:1500]

        # Step 3: synthesise via LLM
        context = f"Search results:\n{search_text}"
        if fetch_text:
            context += f"\n\nPage content (first result):\n{fetch_text}"
        if task.context:
            context += f"\n\nAdditional context:\n{task.context[:500]}"

        messages = [
            ProviderMessage(role="system", content=_SYSTEM),
            ProviderMessage(
                role="user",
                content=f"Research question: {task.description}\n\n{context}",
            ),
        ]
        try:
            request = ProviderRequest(messages=messages, stream=False)
            response = await self._gateway.complete(request)
            return AgentResult(
                task_id=task.id,
                success=True,
                output=response.content,
                tools_used=tools_used,
            )
        except Exception as e:
            logger.error("research_synthesis_failed", error=str(e))
            return AgentResult(
                task_id=task.id,
                success=False,
                output=search_text,
                error=str(e),
                tools_used=tools_used,
            )
