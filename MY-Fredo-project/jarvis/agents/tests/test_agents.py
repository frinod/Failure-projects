from __future__ import annotations

import asyncio
import pytest

from jarvis.agents.base import AgentCapability, AgentResult, AgentTask, IAgent
from jarvis.agents.registry import AgentRegistry
from jarvis.agents.supervisor import AgentSupervisor
from jarvis.agents.system import AgentSystem


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class _EchoAgent(IAgent):
    def __init__(self, agent_id: str, caps: list[str], reply: str = "done") -> None:
        self._id = agent_id
        self._caps = [AgentCapability(c, c) for c in caps]
        self._reply = reply

    @property
    def id(self) -> str:
        return self._id

    @property
    def capabilities(self) -> list[AgentCapability]:
        return self._caps

    async def execute(self, task: AgentTask) -> AgentResult:
        return AgentResult(task_id=task.id, success=True, output=self._reply)


class _SlowAgent(IAgent):
    @property
    def id(self) -> str:
        return "slow"

    @property
    def capabilities(self) -> list[AgentCapability]:
        return [AgentCapability("slow_cap", "slow")]

    async def execute(self, task: AgentTask) -> AgentResult:
        await asyncio.sleep(999)
        return AgentResult(task_id=task.id, success=True, output="never")


class _FailAgent(IAgent):
    @property
    def id(self) -> str:
        return "fail"

    @property
    def capabilities(self) -> list[AgentCapability]:
        return [AgentCapability("fail_cap", "fail")]

    async def execute(self, task: AgentTask) -> AgentResult:
        raise RuntimeError("agent exploded")


def _task(caps: list[str], description: str = "test task") -> AgentTask:
    return AgentTask(id="t1", description=description,
                     required_capabilities=caps, timeout_seconds=2)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

def test_registry_register_and_get():
    reg = AgentRegistry()
    agent = _EchoAgent("a1", ["cap_x"])
    reg.register(agent)
    assert reg.get("a1") is agent


def test_registry_find_capable_match():
    reg = AgentRegistry()
    reg.register(_EchoAgent("a1", ["web_research", "fact_synthesis"]))
    reg.register(_EchoAgent("a2", ["code_writing"]))
    result = reg.find_capable(["web_research"])
    assert len(result) == 1
    assert result[0].id == "a1"


def test_registry_find_capable_all_required():
    reg = AgentRegistry()
    reg.register(_EchoAgent("a1", ["web_research"]))
    reg.register(_EchoAgent("a2", ["web_research", "fact_synthesis"]))
    result = reg.find_capable(["web_research", "fact_synthesis"])
    assert len(result) == 1
    assert result[0].id == "a2"


def test_registry_find_capable_none():
    reg = AgentRegistry()
    reg.register(_EchoAgent("a1", ["code_writing"]))
    assert reg.find_capable(["web_research"]) == []


# ---------------------------------------------------------------------------
# Supervisor
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_supervisor_success():
    sup = AgentSupervisor()
    agent = _EchoAgent("a1", ["cap"], reply="hello")
    task = _task(["cap"])
    result = await sup.supervise(agent, task)
    assert result.success
    assert result.output == "hello"
    assert result.duration_ms >= 0


@pytest.mark.asyncio
async def test_supervisor_timeout():
    sup = AgentSupervisor()
    task = AgentTask(id="t1", description="slow", required_capabilities=["slow_cap"],
                     timeout_seconds=1)
    result = await sup.supervise(_SlowAgent(), task)
    assert not result.success
    assert "timed out" in result.error


@pytest.mark.asyncio
async def test_supervisor_exception_contained():
    sup = AgentSupervisor()
    task = _task(["fail_cap"])
    result = await sup.supervise(_FailAgent(), task)
    assert not result.success
    assert "exploded" in result.error


# ---------------------------------------------------------------------------
# AgentSystem
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_system_delegate_success():
    reg = AgentRegistry()
    reg.register(_EchoAgent("researcher", ["web_research"], reply="research done"))
    system = AgentSystem(reg)
    task = _task(["web_research"])
    result = await system.delegate(task)
    assert result.success
    assert result.output == "research done"


@pytest.mark.asyncio
async def test_system_delegate_no_agent():
    reg = AgentRegistry()
    system = AgentSystem(reg)
    task = _task(["nonexistent_cap"])
    result = await system.delegate(task)
    assert not result.success
    assert "No agent available" in result.error


@pytest.mark.asyncio
async def test_system_delegate_parallel():
    reg = AgentRegistry()
    reg.register(_EchoAgent("a1", ["cap_a"], reply="A"))
    reg.register(_EchoAgent("a2", ["cap_b"], reply="B"))
    system = AgentSystem(reg)
    tasks = [
        AgentTask(id="t1", description="task A", required_capabilities=["cap_a"]),
        AgentTask(id="t2", description="task B", required_capabilities=["cap_b"]),
    ]
    results = await system.delegate_parallel(tasks)
    assert len(results) == 2
    outputs = {r.output for r in results}
    assert outputs == {"A", "B"}


@pytest.mark.asyncio
async def test_system_parallel_respects_max():
    """3 tasks with max_parallel=2 should still complete all 3."""
    reg = AgentRegistry()
    reg.register(_EchoAgent("a1", ["cap_x"], reply="x"))
    system = AgentSystem(reg)
    tasks = [
        AgentTask(id=f"t{i}", description=f"task {i}", required_capabilities=["cap_x"])
        for i in range(3)
    ]
    results = await system.delegate_parallel(tasks, max_parallel=2)
    assert len(results) == 3
    assert all(r.success for r in results)
