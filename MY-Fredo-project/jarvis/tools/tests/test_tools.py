from __future__ import annotations

import pytest

from jarvis.tools.base import ToolResult, ToolSpec
from jarvis.tools.executor import ToolExecutor, parse_tool_call
from jarvis.tools.implementations.file_read import FileReadTool
from jarvis.tools.registry import ToolRegistry


# ---------------------------------------------------------------------------
# parse_tool_call
# ---------------------------------------------------------------------------

def test_parse_tool_call_basic():
    result = parse_tool_call("TOOL_CALL: web_search(query=height of everest)")
    assert result is not None
    name, args = result
    assert name == "web_search"
    assert args["query"] == "height of everest"


def test_parse_tool_call_quoted():
    result = parse_tool_call('TOOL_CALL: http_fetch(url="https://example.com")')
    assert result is not None
    _, args = result
    assert args["url"] == "https://example.com"


def test_parse_tool_call_no_match():
    assert parse_tool_call("Just a normal response.") is None


def test_parse_tool_call_multi_arg():
    result = parse_tool_call("TOOL_CALL: file_read(path=/tmp/test.txt)")
    assert result is not None
    _, args = result
    assert args["path"] == "/tmp/test.txt"


# ---------------------------------------------------------------------------
# ToolRegistry
# ---------------------------------------------------------------------------

def test_registry_register_and_get():
    registry = ToolRegistry()
    tool = FileReadTool()
    registry.register(tool)
    assert registry.get("file_read") is tool


def test_registry_get_missing():
    registry = ToolRegistry()
    assert registry.get("nonexistent") is None


def test_registry_to_prompt_block():
    registry = ToolRegistry()
    registry.register(FileReadTool())
    block = registry.to_prompt_block()
    assert "TOOL_CALL" in block
    assert "file_read" in block


# ---------------------------------------------------------------------------
# ToolExecutor security gates
# ---------------------------------------------------------------------------

class _MockConfig:
    allow_writes = False
    allow_critical = False


class _WriteRequiredTool(FileReadTool):
    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="write_tool",
            description="needs write",
            args_schema={},
            requires_write=True,
        )


class _CriticalTool(FileReadTool):
    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="critical_tool",
            description="needs critical",
            args_schema={},
            requires_critical=True,
        )


@pytest.mark.asyncio
async def test_executor_blocks_write():
    registry = ToolRegistry()
    registry.register(_WriteRequiredTool())
    executor = ToolExecutor(registry=registry, config=_MockConfig())
    result = await executor.execute("write_tool", {})
    assert not result.success
    assert "write access" in result.error


@pytest.mark.asyncio
async def test_executor_blocks_critical():
    registry = ToolRegistry()
    registry.register(_CriticalTool())
    executor = ToolExecutor(registry=registry, config=_MockConfig())
    result = await executor.execute("critical_tool", {})
    assert not result.success
    assert "critical access" in result.error


@pytest.mark.asyncio
async def test_executor_unknown_tool():
    registry = ToolRegistry()
    executor = ToolExecutor(registry=registry, config=_MockConfig())
    result = await executor.execute("ghost", {})
    assert not result.success
    assert "Unknown tool" in result.error


# ---------------------------------------------------------------------------
# FileReadTool
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_file_read_success(tmp_path):
    f = tmp_path / "hello.txt"
    f.write_text("hello world")
    tool = FileReadTool()
    result = await tool.run(path=str(f))
    assert result.success
    assert "hello world" in result.output


@pytest.mark.asyncio
async def test_file_read_missing():
    tool = FileReadTool()
    result = await tool.run(path="/nonexistent/path/file.txt")
    assert not result.success
    assert "not found" in result.error.lower() or "No such" in result.error


@pytest.mark.asyncio
async def test_file_read_no_path():
    tool = FileReadTool()
    result = await tool.run()
    assert not result.success
    assert "required" in result.error
