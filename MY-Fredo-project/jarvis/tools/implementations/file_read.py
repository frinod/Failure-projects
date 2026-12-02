from __future__ import annotations

from pathlib import Path
from typing import Any

from jarvis.tools.base import BaseTool, ToolResult, ToolSpec

_SPEC = ToolSpec(
    name="file_read",
    description="Read the contents of a local file by path",
    args_schema={"path": "absolute or relative file path to read"},
    requires_write=False,
)

_MAX_BYTES = 32_000  # ~32KB cap to avoid flooding context


class FileReadTool(BaseTool):
    @property
    def spec(self) -> ToolSpec:
        return _SPEC

    async def run(self, path: str = "", **_: Any) -> ToolResult:
        if not path:
            return ToolResult(tool_name="file_read", success=False,
                              output="", error="path is required")
        try:
            p = Path(path).expanduser().resolve()
            if not p.exists():
                return ToolResult(tool_name="file_read", success=False,
                                  output="", error=f"File not found: {path}")
            if not p.is_file():
                return ToolResult(tool_name="file_read", success=False,
                                  output="", error=f"Not a file: {path}")

            content = p.read_bytes()[:_MAX_BYTES].decode("utf-8", errors="replace")
            truncated = len(p.read_bytes()) > _MAX_BYTES
            if truncated:
                content += "\n[... truncated ...]"

            return ToolResult(tool_name="file_read", success=True,
                              output=content,
                              metadata={"path": str(p), "truncated": truncated})
        except Exception as e:
            return ToolResult(tool_name="file_read", success=False,
                              output="", error=str(e))
