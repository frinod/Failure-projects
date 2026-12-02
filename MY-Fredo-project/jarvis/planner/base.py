from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class PlanStep:
    id: str
    description: str
    required_capabilities: list[str]
    depends_on: list[str] = field(default_factory=list)  # step ids
    status: StepStatus = StepStatus.PENDING
    result: str = ""
    error: str = ""


@dataclass
class Plan:
    id: str
    goal: str
    steps: list[PlanStep]

    def pending_steps(self) -> list[PlanStep]:
        return [s for s in self.steps if s.status == StepStatus.PENDING]

    def ready_steps(self) -> list[PlanStep]:
        """Steps whose dependencies are all DONE."""
        done_ids = {s.id for s in self.steps if s.status == StepStatus.DONE}
        return [
            s for s in self.steps
            if s.status == StepStatus.PENDING
            and all(dep in done_ids for dep in s.depends_on)
        ]

    def is_complete(self) -> bool:
        return all(s.status in (StepStatus.DONE, StepStatus.SKIPPED, StepStatus.FAILED)
                   for s in self.steps)

    def succeeded(self) -> bool:
        return all(s.status == StepStatus.DONE for s in self.steps)
