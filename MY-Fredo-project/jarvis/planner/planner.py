from __future__ import annotations

import json
import uuid
from typing import TYPE_CHECKING, AsyncGenerator

from jarvis.agents.base import AgentTask
from jarvis.kernel.logging import get_logger
from jarvis.planner.base import Plan, PlanStep, StepStatus
from jarvis.providers.base import ProviderMessage, ProviderRequest

if TYPE_CHECKING:
    from jarvis.agents.system import AgentSystem
    from jarvis.providers.gateway import ProviderGateway

logger = get_logger("planner")

_MAX_STEPS = 10

_PLAN_SYSTEM = """You are a planning engine. Given a goal, produce a JSON execution plan.

Rules:
- Maximum {max_steps} steps.
- Each step must have: id (string), description (string), required_capabilities (list of strings from: web_research, fact_synthesis, document_reading, code_writing, code_review, code_explanation, debugging), depends_on (list of step ids that must complete first).
- Independent steps have empty depends_on and can run in parallel.
- Only create steps that are genuinely needed.
- IMPORTANT: web_research already includes fetching and synthesising results internally. Do NOT add a separate fact_synthesis step after a web_research step — that is redundant. Only use multiple steps when the goal has genuinely distinct sub-tasks (e.g. research AND write code).

Respond with ONLY valid JSON in this exact format:
{{
  "steps": [
    {{"id": "1", "description": "...", "required_capabilities": ["..."], "depends_on": []}},
    {{"id": "2", "description": "...", "required_capabilities": ["..."], "depends_on": ["1"]}}
  ]
}}"""

# Signals a research/information-gathering task
_RESEARCH_KEYWORDS = (
    "research", "investigate", "find out", "look up", "search for", "find information",
)
# Signals a code/creation task
_ACTION_KEYWORDS = (
    "write a", "write me", "write code", "create a", "build a", "implement", "code a",
    "develop a", "make a", "generate a",
)
# Signals an explicit multi-task connector (requires genuinely separate agents)
_MULTI_KEYWORDS = (
    "and then", "and also", "as well as",
)


class Planner:
    def __init__(self, gateway: "ProviderGateway", agent_system: "AgentSystem") -> None:
        self._gateway = gateway
        self._agent_system = agent_system

    async def needs_plan(self, user_text: str) -> bool:
        """
        Fast keyword heuristic — no LLM call, no token cost.
        Returns True only when the query has genuinely distinct sub-tasks:
        - research + action (e.g. "research X and write a function")
        - explicit multi-task connector (e.g. "compare X and Y")
        Single-topic queries (pure research or pure code) go direct.
        """
        lower = user_text.lower()
        has_research = any(kw in lower for kw in _RESEARCH_KEYWORDS)
        has_action = any(kw in lower for kw in _ACTION_KEYWORDS)
        has_multi = any(kw in lower for kw in _MULTI_KEYWORDS)
        return (has_research and has_action) or has_multi

    async def build_plan(self, goal: str) -> Plan:
        """Ask the LLM to produce a structured plan for the goal."""
        messages = [
            ProviderMessage(
                role="system",
                content=_PLAN_SYSTEM.format(max_steps=_MAX_STEPS),
            ),
            ProviderMessage(role="user", content=f"Goal: {goal}"),
        ]
        response = await self._gateway.complete(
            ProviderRequest(messages=messages, stream=False)
        )

        steps = self._parse_steps(response.content, goal)
        plan = Plan(id=str(uuid.uuid4()), goal=goal, steps=steps)
        logger.info("plan_built", plan_id=plan.id, steps=len(steps), goal=goal[:60])
        return plan

    def _parse_steps(self, raw: str, goal: str) -> list[PlanStep]:
        """Parse LLM JSON output into PlanStep list. Falls back to single step."""
        try:
            # Strip markdown fences if present
            text = raw.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            data = json.loads(text.strip())
            steps = []
            for s in data.get("steps", [])[:_MAX_STEPS]:
                steps.append(PlanStep(
                    id=str(s["id"]),
                    description=str(s["description"]),
                    required_capabilities=list(s.get("required_capabilities", [])),
                    depends_on=[str(d) for d in s.get("depends_on", [])],
                ))
            if steps:
                return steps
        except Exception as e:
            logger.warning("plan_parse_failed", error=str(e), raw=raw[:200])

        # Fallback: single research step
        return [PlanStep(
            id="1",
            description=goal,
            required_capabilities=["web_research", "fact_synthesis"],
            depends_on=[],
        )]

    async def execute_plan(self, plan: Plan) -> AsyncGenerator[str, None]:
        """
        Execute a plan step-by-step, yielding progress text.
        Ready steps (all deps done) run in parallel batches.
        """
        yield f"Planning {len(plan.steps)} steps for: {plan.goal}\n\n"

        while not plan.is_complete():
            ready = plan.ready_steps()
            if not ready:
                # Dependency deadlock — mark remaining as skipped
                for s in plan.pending_steps():
                    s.status = StepStatus.SKIPPED
                break

            yield f"Running {len(ready)} step(s) in parallel...\n"

            tasks = [
                AgentTask(
                    id=step.id,
                    description=step.description,
                    required_capabilities=step.required_capabilities,
                    context=self._build_step_context(plan, step),
                )
                for step in ready
            ]

            # Mark running
            for step in ready:
                step.status = StepStatus.RUNNING

            results = await self._agent_system.delegate_parallel(tasks)

            for step, result in zip(ready, results):
                if result.success:
                    step.status = StepStatus.DONE
                    step.result = result.output
                    yield f"✓ Step {step.id}: {step.description[:60]}\n"
                else:
                    step.status = StepStatus.FAILED
                    step.error = result.error
                    yield f"✗ Step {step.id} failed: {result.error[:80]}\n"

        yield "\n"

    def _build_step_context(self, plan: Plan, step: PlanStep) -> str:
        """Inject results of completed dependency steps as context."""
        parts = []
        for dep_id in step.depends_on:
            dep = next((s for s in plan.steps if s.id == dep_id), None)
            if dep and dep.status == StepStatus.DONE and dep.result:
                parts.append(f"Result of step {dep_id} ({dep.description[:40]}):\n{dep.result[:500]}")
        return "\n\n".join(parts)

    def synthesise_results(self, plan: Plan) -> str:
        """Collect all successful step results into a single context block."""
        parts = []
        for step in plan.steps:
            if step.status == StepStatus.DONE and step.result:
                parts.append(f"### {step.description}\n{step.result}")
            elif step.status == StepStatus.FAILED:
                parts.append(f"### {step.description}\n(failed: {step.error})")
        return "\n\n".join(parts)
