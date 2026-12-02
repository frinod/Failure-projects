from __future__ import annotations

from jarvis.tools.base import BaseTool, ToolSpec


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.spec.name] = tool

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def all(self) -> list[BaseTool]:
        return list(self._tools.values())

    def specs(self) -> list[ToolSpec]:
        return [t.spec for t in self._tools.values()]

    def to_prompt_block(self) -> str:
        if not self._tools:
            return ""
        lines = ["AVAILABLE TOOLS — use exactly this format to call a tool:",
                 "  TOOL_CALL: tool_name(arg1=value1, arg2=value2)",
                 "Wait for TOOL_RESULT before continuing your response.", ""]
        for spec in self.specs():
            args = ", ".join(f"{k}: {v}" for k, v in spec.args_schema.items())
            lines.append(f"- {spec.name}({args}): {spec.description}")
        return "\n".join(lines)
