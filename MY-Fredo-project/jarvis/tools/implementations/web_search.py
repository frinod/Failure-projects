from __future__ import annotations

from typing import Any

import httpx

from jarvis.tools.base import BaseTool, ToolResult, ToolSpec

_SPEC = ToolSpec(
    name="web_search",
    description="Search the web and return top results for a query",
    args_schema={"query": "the search query string"},
)

_DDG_URL = "https://api.duckduckgo.com/"


class WebSearchTool(BaseTool):
    @property
    def spec(self) -> ToolSpec:
        return _SPEC

    async def run(self, query: str = "", **_: Any) -> ToolResult:
        if not query:
            return ToolResult(tool_name="web_search", success=False,
                              output="", error="query is required")
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.get(_DDG_URL, params={
                    "q": query, "format": "json", "no_html": "1",
                    "skip_disambig": "1",
                })
                r.raise_for_status()
                data = r.json()

            lines: list[str] = []

            # Instant answer
            if data.get("AbstractText"):
                lines.append(data["AbstractText"])
                if data.get("AbstractURL"):
                    lines.append(f"Source: {data['AbstractURL']}")

            # Related topics
            for topic in data.get("RelatedTopics", [])[:5]:
                if isinstance(topic, dict) and topic.get("Text"):
                    lines.append(f"- {topic['Text']}")
                    if topic.get("FirstURL"):
                        lines.append(f"  {topic['FirstURL']}")

            if not lines:
                return ToolResult(tool_name="web_search", success=True,
                                  output=f"No results found for: {query}")

            return ToolResult(tool_name="web_search", success=True,
                              output="\n".join(lines),
                              metadata={"query": query})
        except Exception as e:
            return ToolResult(tool_name="web_search", success=False,
                              output="", error=str(e))
