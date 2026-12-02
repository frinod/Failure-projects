# Tool Model Specification

## Design Principles

1. Every tool has explicit metadata. No implicit permissions.
2. Tools are stateless. State lives in memory and the kernel.
3. Tools declare their effect level. The execution engine enforces it.
4. Tool inputs are validated before execution. Tool outputs are validated after.
5. Tools fail gracefully. A tool error never crashes the conversation.
6. Tools are discoverable. The model can query the registry.

---

## Tool Metadata Schema

Every tool registered in the tool registry must provide this metadata:

```python
@dataclass
class ToolMetadata:
    id: str                        # Unique, stable. e.g. 'filesystem.read_file'
    name: str                      # Human-readable. e.g. 'Read File'
    description: str               # What it does, for the model and for humans
    effect_level: EffectLevel      # read_only | idempotent | effectful | destructive
    reversible: bool               # Can the action be undone?
    requires_confirmation: bool    # Must user confirm before execution?
    inputs: dict                   # JSON Schema for input validation
    outputs: dict                  # JSON Schema for output validation
    risks: list[str]               # Plain-language risk descriptions
    permissions: list[str]         # Required permission flags
    rate_limit: RateLimit | None   # If applicable
    tags: list[str]                # For discovery: ['filesystem', 'read', 'local']
    examples: list[ToolExample]    # Input/output examples for the model
```

---

## Tool Interface

```python
class ITool(ABC):
    @property
    @abstractmethod
    def metadata(self) -> ToolMetadata: ...

    @abstractmethod
    async def execute(
        self,
        inputs: dict,
        context: ExecutionContext,
    ) -> ToolResult: ...

@dataclass
class ToolResult:
    success: bool
    output: dict | str | None
    error: str | None
    duration_ms: int
    metadata: dict          # Tool-specific metadata (e.g., bytes_read, status_code)
```

---

## Built-in Tools (Phase 1-3)

### Filesystem Tools

**filesystem.read_file**
```
effect_level: read_only
reversible: true
risks: ["May read sensitive files if path is not restricted"]
permissions: ["filesystem.read"]
inputs: { path: string, encoding: string? }
outputs: { content: string, size_bytes: int, mime_type: string }
```

**filesystem.list_directory**
```
effect_level: read_only
reversible: true
risks: []
permissions: ["filesystem.read"]
inputs: { path: string, recursive: bool? }
outputs: { entries: [{ name, type, size, modified }] }
```

**filesystem.write_file**
```
effect_level: effectful
reversible: false
requires_confirmation: false  (confirmation at policy level)
risks: ["Overwrites existing files", "May write to sensitive locations"]
permissions: ["filesystem.write"]
inputs: { path: string, content: string, encoding: string? }
outputs: { bytes_written: int, path: string }
```

**filesystem.delete_file**
```
effect_level: destructive
reversible: false
requires_confirmation: true
risks: ["Permanently deletes file", "Cannot be undone"]
permissions: ["filesystem.write", "filesystem.delete"]
inputs: { path: string }
outputs: { deleted: bool, path: string }
```

### Search Tools

**search.web**
```
effect_level: read_only
reversible: true
risks: ["Query sent to external search provider"]
permissions: ["network.outbound"]
inputs: { query: string, num_results: int? }
outputs: { results: [{ title, url, snippet, published_date? }] }
```

**search.semantic_memory**
```
effect_level: read_only
reversible: true
risks: []
permissions: []
inputs: { query: string, limit: int? }
outputs: { results: [{ content, relevance_score, timestamp }] }
```

### HTTP Tools

**http.get**
```
effect_level: read_only
reversible: true
risks: ["Request sent to external server", "SSRF if URL not validated"]
permissions: ["network.outbound"]
inputs: { url: string, headers: dict? }
outputs: { status_code: int, body: string, headers: dict }
```

**http.post**
```
effect_level: effectful
reversible: false
risks: ["Sends data to external server", "May trigger side effects on server"]
permissions: ["network.outbound", "writes.enabled"]
inputs: { url: string, body: dict | string, headers: dict? }
outputs: { status_code: int, body: string, headers: dict }
```

### Terminal Tools

**terminal.run**
```
effect_level: effectful
reversible: false
risks: [
  "Executes arbitrary shell commands",
  "Can modify filesystem, network, processes",
  "Output may contain sensitive information"
]
permissions: ["terminal.execute", "writes.enabled"]
inputs: {
  command: string,
  cwd: string?,
  timeout_seconds: int?,
  env: dict?
}
outputs: { stdout: string, stderr: string, exit_code: int, duration_ms: int }
```

### Display Tools (HUD)

**display.panel**
```
effect_level: read_only
reversible: true
risks: ["HTML is sanitised but model-authored"]
permissions: []
inputs: {
  title: string,
  html: string,
  slot: 'right' | 'left' | 'wide',
  accent: 'default' | 'amber' | 'violet' | 'green' | 'red',
  hold: 'turn' | 'sticky'
}
outputs: { panel_id: string }
```

**display.blade**
```
effect_level: read_only
reversible: true
risks: []
permissions: []
inputs: {
  title: string,
  kind: 'article' | 'image' | 'gallery' | 'video' | 'embed' | 'markup' | 'camera',
  url: string?,
  images: [string]?,
  html: string?,
  size: 'compact' | 'tall' | 'wide' | 'full',
  hold: 'turn' | 'sticky'
}
outputs: { blade_id: string }
```

---

## Tool Registry

The tool registry is the single source of truth for available tools.

```python
class ToolRegistry:
    def register(self, tool: ITool) -> None: ...
    def get(self, tool_id: str) -> ITool | None: ...
    def list(self, tags: list[str] | None = None) -> list[ToolMetadata]: ...
    def search(self, query: str) -> list[ToolMetadata]: ...
    def validate_inputs(self, tool_id: str, inputs: dict) -> ValidationResult: ...
```

### Tool Discovery

The model can query the registry to discover available tools. This is how the model knows what it can do without having every tool in its context window.

```
Tool: registry.search
Input: { query: "send email" }
Output: [
  { id: "email.send", name: "Send Email", effect_level: "destructive", ... },
  { id: "email.draft", name: "Draft Email", effect_level: "effectful", ... }
]
```

---

## MCP Integration

MCP (Model Context Protocol) servers are registered as tool providers in the tool registry. Each MCP server's tools are wrapped in the standard `ITool` interface with auto-generated metadata.

```python
class MCPToolProvider:
    def __init__(self, server_config: MCPServerConfig): ...
    async def load_tools(self) -> list[ITool]: ...
    # Each MCP tool gets:
    # - id: f"mcp.{server_name}.{tool_name}"
    # - effect_level: inferred from tool name (verb heuristic) or explicit config
    # - permissions: from MCP server config
```

MCP tool effect levels can be overridden in configuration:
```yaml
mcp_servers:
  exa:
    default_effect_level: read_only
    tool_overrides:
      create_collection: effectful
  home_assistant:
    default_effect_level: effectful
    tool_overrides:
      get_state: read_only
      list_entities: read_only
```

---

## Tool Execution Context

Every tool execution receives a context object:

```python
@dataclass
class ExecutionContext:
    trace_id: str              # Links to the conversation turn
    user_id: str               # Who is asking
    session_id: str            # Current session
    permissions: set[str]      # Active permissions for this turn
    working_dir: str           # Allowed working directory
    allowed_roots: list[str]   # Allowed filesystem roots
    timeout_seconds: int       # Maximum execution time
    budget_remaining: float    # Remaining cost budget for this turn
```

---

## Failure Modes

Every tool must handle these failure modes gracefully:

1. **Input validation failure**: Return `ToolResult(success=False, error="Invalid input: ...")` before executing.
2. **Permission denied**: Return `ToolResult(success=False, error="Permission denied: requires ...")`.
3. **Timeout**: Return `ToolResult(success=False, error="Timed out after Xs")`.
4. **External service unavailable**: Return `ToolResult(success=False, error="Service unavailable: ...")`.
5. **Unexpected exception**: Catch all exceptions, log them, return `ToolResult(success=False, error="Unexpected error")`.

Tools must NEVER:
- Raise unhandled exceptions to the execution engine.
- Block indefinitely (always respect the timeout).
- Log secrets or sensitive data.
- Access resources outside their declared permissions.
