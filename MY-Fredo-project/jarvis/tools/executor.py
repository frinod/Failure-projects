from __future__ import annotations

import re
from typing import Any

from jarvis.kernel.config import Config
from jarvis.kernel.logging import get_logger
from jarvis.tools.base import ToolResult
from jarvis.tools.registry import ToolRegistry

logger = get_logger("tools.executor")

# Matches: TOOL_CALL: name(key=value, key2=value2)
_CALL_RE = re.compile(r"TOOL_CALL:\s*(\w+)\(([^)]*)\)")


def parse_tool_call(text: str) -> tuple[str, dict[str, str]] | None:
    m = _CALL_RE.search(text)
    if not m:
        return None
    name = m.group(1)
    raw_args = m.group(2).strip()
    args: dict[str, str] = {}
    if raw_args:
        for part in raw_args.split(","):
            part = part.strip()
            if "=" in part:
                k, _, v = part.partition("=")
                args[k.strip()] = v.strip().strip("\"'")
            else:
                args[part] = part
    return name, args


def strip_tool_preamble(text: str) -> str:
    """Remove reasoning/thinking text that appears before a TOOL_CALL line."""
    m = _CALL_RE.search(text)
    if m:
        return text[m.end():].lstrip()
    return text


class ToolExecutor:
    def __init__(self, registry: ToolRegistry, config: Config) -> None:
        self._registry = registry
        self._config = config

    async def execute(self, name: str, args: dict[str, Any]) -> ToolResult:
        tool = self._registry.get(name)
        if tool is None:
            logger.warning("tool_not_found", name=name)
            return ToolResult(tool_name=name, success=False, output="",
                              error=f"Unknown tool: {name}")

        spec = tool.spec
        if spec.requires_write and not self._config.allow_writes:
            logger.warning("tool_blocked_write", name=name)
            return ToolResult(tool_name=name, success=False, output="",
                              error=f"Tool '{name}' requires write access (JARVIS_ALLOW_WRITES=true)")

        if spec.requires_critical and not self._config.allow_critical:
            logger.warning("tool_blocked_critical", name=name)
            return ToolResult(tool_name=name, success=False, output="",
                              error=f"Tool '{name}' requires critical access (JARVIS_ALLOW_CRITICAL=true)")

        try:
            result = await tool.run(**args)
            logger.info("tool_executed", name=name, success=result.success,
                        args=list(args.keys()))
            return result
        except Exception as e:
            logger.error("tool_error", name=name, error=str(e))
            return ToolResult(tool_name=name, success=False, output="", error=str(e))
