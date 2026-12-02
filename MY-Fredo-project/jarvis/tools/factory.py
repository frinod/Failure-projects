from __future__ import annotations

from jarvis.kernel.config import Config
from jarvis.tools.executor import ToolExecutor
from jarvis.tools.implementations.file_read import FileReadTool
from jarvis.tools.implementations.http_fetch import HttpFetchTool
from jarvis.tools.implementations.web_search import WebSearchTool
from jarvis.tools.registry import ToolRegistry


def build_tools(config: Config) -> tuple[ToolRegistry, ToolExecutor]:
    registry = ToolRegistry()
    registry.register(WebSearchTool())
    registry.register(FileReadTool())
    registry.register(HttpFetchTool())
    executor = ToolExecutor(registry=registry, config=config)
    return registry, executor
