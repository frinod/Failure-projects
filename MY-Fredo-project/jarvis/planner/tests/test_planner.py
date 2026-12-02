from __future__ import annotations

import pytest

from jarvis.agents.base import AgentCapability, AgentResult, AgentTask, IAgent
from jarvis.agents.registry import AgentRegistry
from jarvis.agents.system import AgentSystem
from jarvis.planner.base import Plan, PlanStep, StepStatus
from jarvis.planner.planner import Planner
from jarvis.providers.base import (
    IProvider,
    ProviderRequest,
    ProviderResponse,
    TokenUsage,
)
from jarvis.providers.gateway import ProviderGateway


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class _MockProvider(IProvider):
    def __init__(self, reply: str) -> None:
        self._reply = reply

    @property
    def name(self) -> str:
        return "mock"

    @property
    def capabilities(self) -> list[str]:
        return ["reasoning"]

    async def complete(self, request: ProviderRequest) -> ProviderResponse:
        return ProviderResponse(
            content=self._reply,
            provider_name="mock",
            model="mock",
            usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
            latency_ms=1.0,
        )

    async def stream(self, request: ProviderRequest):
        yield self._reply

    async def health(self) -> bool:
        return True


class _EchoAgent(IAgent):
    def __init__(self, caps: list[str]) -> None:
        self._caps = [AgentCapability(c, c) for c in caps]

    @property
    def id(self) -> str:
        return "echo"

    @property
    def capabilities(self) -> list[AgentCapability]:
        return self._caps

    async def execute(self, task: AgentTask) -> AgentResult:
        return AgentResult(task_id=task.id, success=True, output=f"result:{task.description}")


def _make_planner(llm_reply: str, agent_caps: list[str] | None = None) -> Planner:
    gw = ProviderGateway()
    gw.register(_MockProvider(llm_reply), priority=10)
    reg = AgentRegistry()
    caps = agent_caps or ["web_research", "fact_synthesis", "code_writing",
                          "code_review", "code_explanation", "debugging",
                          "document_reading"]
    reg.register(_EchoAgent(caps))
    system = AgentSystem(reg)
    return Planner(gateway=gw, agent_system=system)


# ---------------------------------------------------------------------------
# Plan base types
# ---------------------------------------------------------------------------

def test_plan_ready_steps_no_deps():
    plan = Plan(id="p1", goal="test", steps=[
        PlanStep(id="1", description="a", required_capabilities=[]),
        PlanStep(id="2", description="b", required_capabilities=[]),
    ])
    ready = plan.ready_steps()
    assert len(ready) == 2


def test_plan_ready_steps_with_deps():
    plan = Plan(id="p1", goal="test", steps=[
        PlanStep(id="1", description="a", required_capabilities=[], status=StepStatus.DONE),
        PlanStep(id="2", description="b", required_capabilities=[], depends_on=["1"]),
        PlanStep(id="3", description="c", required_capabilities=[], depends_on=["2"]),
    ])
    ready = plan.ready_steps()
    assert len(ready) == 1
    assert ready[0].id == "2"


def test_plan_is_complete_all_done():
    plan = Plan(id="p1", goal="test", steps=[
        PlanStep(id="1", description="a", required_capabilities=[], status=StepStatus.DONE),
        PlanStep(id="2", description="b", required_capabilities=[], status=StepStatus.DONE),
    ])
    assert plan.is_complete()
    assert plan.succeeded()


def test_plan_is_complete_with_failure():
    plan = Plan(id="p1", goal="test", steps=[
        PlanStep(id="1", description="a", required_capabilities=[], status=StepStatus.DONE),
        PlanStep(id="2", description="b", required_capabilities=[], status=StepStatus.FAILED),
    ])
    assert plan.is_complete()
    assert not plan.succeeded()


def test_plan_not_complete_pending():
    plan = Plan(id="p1", goal="test", steps=[
        PlanStep(id="1", description="a", required_capabilities=[], status=StepStatus.DONE),
        PlanStep(id="2", description="b", required_capabilities=[]),
    ])
    assert not plan.is_complete()


# ---------------------------------------------------------------------------
# Planner._parse_steps
# ---------------------------------------------------------------------------

def test_parse_steps_valid_json():
    planner = _make_planner("NO")
    raw = '{"steps": [{"id": "1", "description": "search", "required_capabilities": ["web_research"], "depends_on": []}]}'
    steps = planner._parse_steps(raw, "test goal")
    assert len(steps) == 1
    assert steps[0].id == "1"
    assert steps[0].required_capabilities == ["web_research"]


def test_parse_steps_markdown_fenced():
    planner = _make_planner("NO")
    raw = '```json\n{"steps": [{"id": "1", "description": "do it", "required_capabilities": ["code_writing"], "depends_on": []}]}\n```'
    steps = planner._parse_steps(raw, "test")
    assert len(steps) == 1
    assert steps[0].required_capabilities == ["code_writing"]


def test_parse_steps_invalid_json_fallback():
    planner = _make_planner("NO")
    steps = planner._parse_steps("not json at all", "fallback goal")
    assert len(steps) == 1
    assert steps[0].description == "fallback goal"


def test_parse_steps_max_10():
    planner = _make_planner("NO")
    many = [{"id": str(i), "description": f"step {i}", "required_capabilities": ["web_research"], "depends_on": []}
            for i in range(15)]
    import json
    raw = json.dumps({"steps": many})
    steps = planner._parse_steps(raw, "goal")
    assert len(steps) == 10


# ---------------------------------------------------------------------------
# Planner.needs_plan
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_needs_plan_yes():
    planner = _make_planner("YES")
    assert await planner.needs_plan("research quantum computing and write code") is True


@pytest.mark.asyncio
async def test_needs_plan_no():
    planner = _make_planner("NO")
    assert await planner.needs_plan("what time is it") is False


# ---------------------------------------------------------------------------
# Planner.execute_plan
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_execute_plan_single_step():
    planner = _make_planner("NO")
    plan = Plan(id="p1", goal="test", steps=[
        PlanStep(id="1", description="research something",
                 required_capabilities=["web_research"]),
    ])
    chunks = []
    async for chunk in planner.execute_plan(plan):
        chunks.append(chunk)
    output = "".join(chunks)
    assert "✓" in output
    assert plan.steps[0].status == StepStatus.DONE


@pytest.mark.asyncio
async def test_execute_plan_dependency_order():
    planner = _make_planner("NO")
    plan = Plan(id="p1", goal="test", steps=[
        PlanStep(id="1", description="step one", required_capabilities=["web_research"]),
        PlanStep(id="2", description="step two", required_capabilities=["fact_synthesis"],
                 depends_on=["1"]),
    ])
    async for _ in planner.execute_plan(plan):
        pass
    assert plan.steps[0].status == StepStatus.DONE
    assert plan.steps[1].status == StepStatus.DONE
    # step 2 result should contain context from step 1
    assert plan.steps[1].result != ""


@pytest.mark.asyncio
async def test_execute_plan_failed_step_continues():
    """A failed step should not block unrelated steps."""
    from jarvis.agents.base import AgentCapability, AgentResult, AgentTask, IAgent

    class _FailAgent(IAgent):
        @property
        def id(self) -> str:
            return "fail_agent"

        @property
        def capabilities(self) -> list[AgentCapability]:
            return [AgentCapability("fail_cap", "fails")]

        async def execute(self, task: AgentTask) -> AgentResult:
            return AgentResult(task_id=task.id, success=False, output="", error="intentional")

    gw = ProviderGateway()
    gw.register(_MockProvider("NO"), priority=10)
    reg = AgentRegistry()
    reg.register(_FailAgent())
    reg.register(_EchoAgent(["web_research"]))
    system = AgentSystem(reg)
    planner = Planner(gateway=gw, agent_system=system)

    plan = Plan(id="p1", goal="test", steps=[
        PlanStep(id="1", description="will fail", required_capabilities=["fail_cap"]),
        PlanStep(id="2", description="will succeed", required_capabilities=["web_research"]),
    ])
    async for _ in planner.execute_plan(plan):
        pass
    assert plan.steps[0].status == StepStatus.FAILED
    assert plan.steps[1].status == StepStatus.DONE


# ---------------------------------------------------------------------------
# Planner.synthesise_results
# ---------------------------------------------------------------------------

def test_synthesise_results():
    planner = _make_planner("NO")
    plan = Plan(id="p1", goal="test", steps=[
        PlanStep(id="1", description="search", required_capabilities=[],
                 status=StepStatus.DONE, result="found stuff"),
        PlanStep(id="2", description="code", required_capabilities=[],
                 status=StepStatus.FAILED, error="oops"),
    ])
    summary = planner.synthesise_results(plan)
    assert "found stuff" in summary
    assert "oops" in summary
