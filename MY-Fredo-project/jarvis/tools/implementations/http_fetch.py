from __future__ import annotations

from typing import Any

import httpx

from jarvis.tools.base import BaseTool, ToolResult, ToolSpec

_SPEC = ToolSpec(
    name="http_fetch",
    description="Fetch the text content of any public URL",
    args_schema={"url": "the full URL to fetch (http or https)"},
)

_MAX_CHARS = 32_000


class HttpFetchTool(BaseTool):
    @property
    def spec(self) -> ToolSpec:
        return _SPEC

    async def run(self, url: str = "", **_: Any) -> ToolResult:
        if not url:
            return ToolResult(tool_name="http_fetch", success=False,
                              output="", error="url is required")
        if not url.startswith(("http://", "https://")):
            return ToolResult(tool_name="http_fetch", success=False,
                              output="", error="url must start with http:// or https://")
        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
                r = await client.get(url, headers={"User-Agent": "JARVIS/1.0"})
                r.raise_for_status()
                text = r.text[:_MAX_CHARS]
                if len(r.text) > _MAX_CHARS:
                    text += "\n[... truncated ...]"
                return ToolResult(tool_name="http_fetch", success=True,
                                  output=text,
                                  metadata={"url": url, "status": r.status_code})
        except Exception as e:
            return ToolResult(tool_name="http_fetch", success=False,
                              output="", error=str(e))
