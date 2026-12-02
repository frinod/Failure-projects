# Agent Model Specification

## Overview

The agent system enables JARVIS to delegate complex sub-tasks to specialist agents. The orchestrating brain remains the single point of authority; agents are workers, not orchestrators.

---

## Design Principles

1. The brain is the only orchestrator. Agents do not orchestrate other agents.
2. Agents are stateless. State lives in working memory, passed in via context.
3. Agents declare their capabilities. The system routes tasks to capable agents.
4. Agents have the same tool access as the main execution engine, subject to the same permission policies.
5. Agent results are always verified before being used.

---

## Agent Interface

```python
@dataclass
class AgentCapability:
    id: str
    description: str

@dataclass
class AgentTask:
    id: str
    description: str
    required_capabilities: list[str]
    inputs: dict
    context: ExecutionContext
    timeout_seconds: int = 120

@dataclass
class AgentResult:
    task_id: str
    success: bool
    output: str | dict | None
    error: str | None
    tools_used: list[str]
    duration_ms: int

class IAgent(ABC):
    @property
    @abstractmethod
    def id(self) -> str: ...

    @property
    @abstractmethod
    def capabilities(self) -> list[AgentCapability]: ...

    @abstractmethod
    async def execute(self, task: AgentTask) -> AgentResult: ...

    def cancel(self) -> None: ...  # Optional, for long-running agents
```

---

## Agent System

```python
class AgentSystem:
    def register(self, agent: IAgent) -> None: ...

    async def delegate(self, task: AgentTask) -> AgentResult:
        # Find capable agents
        # Select best agent (by capability match + availability)
        # Execute with timeout
        # Return result

    async def delegate_parallel(
        self,
        tasks: list[AgentTask],
        max_parallel: int = 3,
    ) -> list[AgentResult]:
        # Execute independent tasks in parallel
        # Respect max_parallel limit
        # Return all results (including failures)
```

---

## Built-in Agents (Phase 5)

### ResearchAgent

**Capabilities**: `web_research`, `document_reading`, `fact_synthesis`

**What it does**: Given a research question, searches the web, reads relevant pages, and synthesises a structured answer.

**Tools used**: `search.web`, `http.get`, `display.panel`

**Example task**:
```
description: "Research the current state of quantum computing and summarise key developments in 2024"
required_capabilities: ["web_research", "fact_synthesis"]
```

### CodeAgent

**Capabilities**: `code_writing`, `code_review`, `code_explanation`, `debugging`

**What it does**: Writes, reviews, explains, and debugs code. Uses a code-optimised model if available.

**Tools used**: `filesystem.read_file`, `filesystem.write_file`, `terminal.run`

**Example task**:
```
description: "Write a Python function that parses a CSV file and returns a list of dicts"
required_capabilities: ["code_writing"]
```

### WritingAgent

**Capabilities**: `drafting`, `editing`, `formatting`, `summarisation`

**What it does**: Drafts, edits, and formats documents. Summarises long content.

**Tools used**: `filesystem.read_file`, `filesystem.write_file`, `display.blade`

---

## Supervision

The agent supervisor monitors running agents and intervenes when:

1. **Timeout**: Agent exceeds `timeout_seconds`. Cancel and return partial result.
2. **Budget exceeded**: Agent's tool calls exceed the per-task cost budget. Cancel.
3. **Loop detected**: Agent calls the same tool with the same inputs 3+ times. Cancel.
4. **Permission violation**: Agent attempts a tool call it doesn't have permission for. Deny and log.

```python
class AgentSupervisor:
    async def supervise(
        self,
        agent: IAgent,
        task: AgentTask,
    ) -> AgentResult:
        # Wrap agent.execute() with:
        # - timeout enforcement
        # - budget tracking
        # - loop detection
        # - permission enforcement
        # - result validation
```

---

## Parallel Execution

Independent tasks can run in parallel. The agent system determines independence:

- Tasks are independent if they have no shared inputs/outputs.
- Tasks are independent if neither depends on the other's result.
- Maximum parallel agents: configurable (default 3).

```python
# Example: research + code tasks are independent
tasks = [
    AgentTask(description="Research quantum computing", ...),
    AgentTask(description="Write a Python parser", ...),
]
results = await agent_system.delegate_parallel(tasks)
```

---

## Result Aggregation

When multiple agents complete tasks, the brain aggregates their results into a coherent response:

1. Collect all `AgentResult` objects.
2. Filter out failures (log them, include error summary in response).
3. Pass successful results to the brain for synthesis.
4. Brain generates a unified response that references all results.
