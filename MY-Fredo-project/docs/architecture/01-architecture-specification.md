# JARVIS Architecture Specification

## Design Principles

1. Capability-driven, not provider-driven. AI providers are replaceable implementations behind common interfaces.
2. One authoritative execution path. No duplicate orchestrators.
3. Every major capability is replaceable.
4. Every tool has explicit metadata: permissions, inputs, outputs, risks, effect level.
5. Effectful actions have policy/permission controls.
6. Read-only and effectful actions are distinguishable at every layer.
7. External API failures degrade gracefully.
8. All important operations are observable and traceable.
9. Security is designed from the beginning.
10. Tests are written alongside implementation.

---

## Authoritative Execution Flow

```
USER INPUT
  │
  ▼
PERCEPTION LAYER
  (microphone, wake word, VAD, STT, camera, screen, OCR)
  │  event: { type: 'utterance', text, traceId }
  ▼
JARVIS KERNEL
  (event bus, lifecycle, config, logging, telemetry)
  │  dispatches to Brain
  ▼
BRAIN
  (intent recognition, contextual reasoning, conversation management)
  │  produces: Plan
  ▼
PLANNER
  (multi-step planning, dependency resolution, risk assessment)
  │  produces: ExecutionPlan { steps[], permissions_required[] }
  ▼
PERMISSION CHECK
  (policy engine, confirmation policies, audit log)
  │  approved: ExecutionPlan
  ▼
EXECUTION ENGINE
  (step execution, tool selection, retries, rollback, verification)
  │  calls tools via Tool Registry
  ▼
TOOL REGISTRY → TOOL
  (filesystem, terminal, browser, APIs, Git, documents, MCP servers)
  │  result: ToolResult
  ▼
VERIFICATION
  (result validation, success/failure assessment)
  │
  ▼
MEMORY UPDATE
  (working memory, episodic memory, semantic memory)
  │
  ▼
RESPONSE SYNTHESIS
  (text generation, formatting for output modality)
  │
  ▼
INTERFACE LAYER
  (voice TTS, text, HUD panels/blades, system status)
  │
  ▼
USER OUTPUT
```

### Multi-Step Operation Flow

```
REQUEST
  → PLAN (decompose into steps)
  → PERMISSION CHECK (per step, per effect level)
  → EXECUTE (one step at a time or parallel where safe)
  → OBSERVE RESULT (capture output, errors)
  → VERIFY (did the step achieve its goal?)
  → RECOVER/RETRY IF SAFE (idempotent steps only)
  → SYNTHESIZE (combine results into coherent response)
  → RESPOND
```

### AI Model Selection Flow

```
REQUEST
  → REQUIRED CAPABILITIES (reasoning, vision, code, fast, cheap, ...)
  → PROVIDER HEALTH CHECK (is the provider reachable?)
  → MODEL ROUTING (select best model for capabilities + constraints)
  → EXECUTION (call the model)
  → FALLBACK IF REQUIRED (next best model/provider)
  → RESULT VALIDATION (did the model produce valid output?)
```

---

## Layer Specifications

### Layer 1: JARVIS KERNEL

The kernel is the foundation. Everything else depends on it. Nothing in the kernel depends on any other layer.

**Responsibilities:**
- Lifecycle management (boot, shutdown, restart, health)
- Configuration service (load, validate, hot-reload safe settings)
- Event bus (publish/subscribe, typed events, trace IDs)
- Application state (phase machine, global context)
- Logging (structured, levelled, with trace IDs)
- Telemetry (metrics, traces, exportable to OpenTelemetry)
- Secrets management (never in source, OS keychain or vault)

**Key interfaces:**
```
IEventBus:
  publish(event: KernelEvent): void
  subscribe(type: string, handler: EventHandler): Unsubscribe

IConfig:
  get<T>(key: string, default?: T): T
  watch(key: string, handler: (value) => void): Unsubscribe

ILogger:
  info/warn/error/debug(message: string, context?: object): void

ITelemetry:
  startSpan(name: string, parentId?: string): Span
  recordMetric(name: string, value: number, tags?: object): void
```

**Phase state machine:**
```
OFFLINE → BOOTING → DORMANT → LISTENING → THINKING → EXECUTING → SPEAKING → DORMANT
                                    ↑                                          │
                                    └──────────────────────────────────────────┘
```

---

### Layer 2: AI PROVIDER MESH

The provider mesh is the abstraction over all AI models and services. Business logic never imports a provider SDK directly.

**Responsibilities:**
- Provider registry (register, discover, list providers)
- Model registry (models with declared capabilities)
- Capability registry (what capabilities exist, which models have them)
- Health checks (periodic probes, circuit breakers)
- Routing (select best provider/model for a request)
- Fallback (try next provider on failure)
- Quota/rate limit tracking
- Latency tracking (rolling average per model)
- Cost awareness (token cost per model, budget tracking)
- Model selection (capability-based, not name-based)

**Key interfaces:**
```
IProvider:
  id: string
  capabilities: Capability[]
  health(): Promise<HealthStatus>
  complete(request: CompletionRequest): Promise<CompletionResponse>
  stream(request: CompletionRequest): AsyncIterable<CompletionChunk>

IProviderMesh:
  register(provider: IProvider): void
  route(capabilities: Capability[], constraints: RoutingConstraints): IProvider
  fallback(failed: IProvider, capabilities: Capability[]): IProvider | null

Capability enum:
  REASONING, FAST_RESPONSE, VISION, CODE, LONG_CONTEXT,
  FUNCTION_CALLING, STREAMING, LOCAL, FREE_TIER, ...
```

**Routing algorithm:**
1. Filter providers by required capabilities
2. Filter by health status (exclude unhealthy)
3. Filter by constraints (max cost, max latency, local-only)
4. Score remaining by: latency × weight + cost × weight + quality × weight
5. Return highest score; on failure, return next

**Providers to implement (Phase 1):**
- OpenAI (GPT-4o, GPT-4o-mini)
- Anthropic (Claude Sonnet, Claude Haiku)
- Google (Gemini Flash, Gemini Pro)
- NVIDIA NIM (free tier models)
- OpenRouter (aggregator, many models)
- Local (Ollama, LM Studio)

---

### Layer 3: BRAIN

The brain translates user input into structured intent and plans.

**Responsibilities:**
- Intent recognition (what does the user want?)
- Contextual reasoning (given memory + context, what is the right interpretation?)
- Conversation management (multi-turn context, topic tracking)
- Planning (decompose complex requests into steps)
- Decision making (when to ask for clarification, when to proceed)

**Key interfaces:**
```
IBrain:
  process(input: UserInput, context: ConversationContext): Promise<BrainOutput>

BrainOutput:
  intent: Intent
  plan: Plan | null          // null for simple single-step responses
  response: string | null    // null if execution is needed first
  clarification: string | null  // ask user for more info

Intent:
  type: 'query' | 'command' | 'conversation' | 'system'
  confidence: number
  entities: Entity[]
  requires_execution: boolean
```

**Conversation management:**
- Working memory holds the current conversation (last N turns)
- Context window management (summarise old turns when approaching limit)
- Topic tracking (detect topic changes, preserve relevant context)
- Persona consistency (system prompt loaded from config, not hardcoded)

---

### Layer 4: PLANNER

The planner decomposes complex requests into executable steps.

**Responsibilities:**
- Decompose multi-step requests into ordered steps
- Identify dependencies between steps
- Assess risk level of each step
- Identify required permissions
- Produce a verifiable plan

**Key interfaces:**
```
IPlanner:
  plan(intent: Intent, context: PlanningContext): Promise<ExecutionPlan>

ExecutionPlan:
  id: string
  steps: PlanStep[]
  estimated_cost: CostEstimate
  risk_level: 'low' | 'medium' | 'high' | 'critical'

PlanStep:
  id: string
  description: string
  tool: string
  inputs: object
  depends_on: string[]       // step ids
  effect_level: EffectLevel
  reversible: boolean
  verification: VerificationSpec
```

---

### Layer 5: EXECUTION ENGINE

The execution engine runs plans, handles failures, and verifies results.

**Responsibilities:**
- Execute plan steps in dependency order
- Parallel execution where steps are independent and safe
- Retry idempotent steps on transient failure
- Rollback where possible on failure
- Verify each step result against its spec
- Synthesize final response from step results

**Key interfaces:**
```
IExecutionEngine:
  execute(plan: ExecutionPlan, context: ExecutionContext): Promise<ExecutionResult>

ExecutionResult:
  success: boolean
  step_results: StepResult[]
  final_output: string
  audit_entries: AuditEntry[]

StepResult:
  step_id: string
  success: boolean
  output: unknown
  error?: Error
  retries: number
  duration_ms: number
```

**Retry policy:**
- Transient errors (network, rate limit): exponential backoff, max 3 retries
- Tool errors: no retry (tool returned an error, not a transient failure)
- Destructive steps: no retry (cannot safely repeat)
- Idempotent steps: retry up to 3 times

---

### Layer 6: TOOL OS

The tool layer provides access to the operating environment.

**Responsibilities:**
- Filesystem (read, write, search, watch)
- Terminal (execute commands, manage processes)
- Browser (navigate, read, interact)
- Applications (control desktop apps)
- APIs (HTTP, GraphQL, WebSocket)
- Git (clone, commit, push, diff)
- Documents (read/write Office, PDF, Markdown)
- Automation (scheduled tasks, triggers)

**Tool metadata schema (every tool must declare):**
```
ToolMetadata:
  id: string                    // unique, stable identifier
  name: string                  // human-readable
  description: string           // what it does
  effect_level: EffectLevel     // read-only | idempotent | effectful | destructive
  reversible: boolean           // can the action be undone?
  requires_confirmation: boolean // must user confirm before execution?
  inputs: JSONSchema            // validated before execution
  outputs: JSONSchema           // validated after execution
  risks: string[]               // plain-language risk descriptions
  permissions: Permission[]     // required permissions
  rate_limit: RateLimit | null  // if applicable
```

**Effect levels:**
- `read-only`: reads data, changes nothing (always allowed)
- `idempotent`: changes state but safe to repeat (allowed with policy)
- `effectful`: changes state, not safe to repeat (requires permission)
- `destructive`: irreversible (requires explicit confirmation)

---

### Layer 7: PERCEPTION

The perception layer handles all sensory input.

**Responsibilities:**
- Microphone capture (continuous, low-latency)
- Voice activity detection (local, energy-based + ML)
- Wake word detection (offline, pluggable)
- Speech-to-text (pluggable providers)
- Utterance assembly (segment accumulation, endpointing)
- Echo cancellation (filter JARVIS's own voice)
- Barge-in detection (interrupt signal on speech onset)
- Camera capture (single frame, video stream, rolling buffer)
- Screenshot capture
- OCR (text extraction from images)
- Vision (image understanding via multimodal models)
- Multimodal input (combine voice + vision + screen)

**Key interfaces:**
```
IPerception:
  start(): Promise<void>
  stop(): void
  on(event: PerceptionEvent, handler: Handler): Unsubscribe

PerceptionEvent types:
  wake_word_detected: { trailing: string }
  speech_start: {}                          // barge-in trigger
  utterance: { text: string, confidence: number }
  partial_transcript: { text: string }
  frame_captured: { data: string, mimeType: string }
  level_changed: { level: number }          // mic level for UI

ISTTProvider:
  transcribe(audio: Blob): Promise<TranscriptResult>

ITTSProvider:
  synthesize(text: string): Promise<AudioBuffer>
  stream(text: string): AsyncIterable<AudioChunk>
```

---

### Layer 8: MEMORY

The memory system provides persistence and retrieval across sessions.

**Responsibilities:**
- Working memory (current conversation, tool results, active context)
- Episodic memory (past conversations, events, with timestamps)
- Semantic memory (user preferences, facts, learned knowledge)
- Long-term knowledge (persistent facts that don't expire)
- Retrieval (semantic search, recency, relevance scoring)
- Memory consolidation (compress old episodic memory into semantic)
- Forgetting (privacy-respecting expiry policies)

**Key interfaces:**
```
IMemory:
  // Working memory (in-process, current session)
  setWorking(key: string, value: unknown): void
  getWorking(key: string): unknown

  // Episodic memory (persistent, time-indexed)
  recordEpisode(episode: Episode): Promise<void>
  recallEpisodes(query: string, limit: number): Promise<Episode[]>

  // Semantic memory (persistent, vector-indexed)
  store(fact: Fact): Promise<void>
  retrieve(query: string, limit: number): Promise<Fact[]>

  // User preferences
  setPreference(key: string, value: unknown): Promise<void>
  getPreference(key: string): Promise<unknown>

Episode:
  id: string
  timestamp: Date
  type: 'conversation' | 'tool_execution' | 'observation'
  content: string
  embedding?: number[]
  metadata: object
```

**Storage backends:**
- Working memory: in-process Map
- Episodic + semantic: SQLite (local) with vector extension, or PostgreSQL + pgvector
- Embeddings: local model (nomic-embed-text via Ollama) or API (OpenAI text-embedding-3-small)

---

### Layer 9: AGENT SYSTEM

The agent system enables delegation to specialist sub-agents.

**Responsibilities:**
- Specialist agents (code, research, writing, data, system)
- Delegation (route sub-tasks to appropriate agents)
- Parallel execution (run independent agents concurrently)
- Supervision (monitor agent progress, intervene on failure)
- Result aggregation (combine outputs from multiple agents)

**Key interfaces:**
```
IAgent:
  id: string
  capabilities: Capability[]
  execute(task: AgentTask): Promise<AgentResult>
  cancel(): void

IAgentSystem:
  register(agent: IAgent): void
  delegate(task: AgentTask): Promise<AgentResult>
  delegateParallel(tasks: AgentTask[]): Promise<AgentResult[]>
```

**Built-in agents (Phase 2+):**
- ResearchAgent: web search, document reading, fact synthesis
- CodeAgent: write, review, test, debug code
- WritingAgent: draft, edit, format documents
- DataAgent: analyse data, generate charts, run calculations
- SystemAgent: OS operations, file management, process control

---

### Layer 10: DEVICE CONTROL

External device and service integration.

**Responsibilities:**
- Smart home (Home Assistant, Matter, Zigbee)
- Phone (Android via ADB, iOS via shortcuts)
- IoT devices
- External services (calendar, email, messaging)
- Notifications (push, desktop, voice)

**Key interfaces:**
```
IDeviceProvider:
  id: string
  devices(): Promise<Device[]>
  execute(deviceId: string, command: DeviceCommand): Promise<DeviceResult>
```

---

### Layer 11: INTERFACE

The interface layer handles all output to the user.

**Responsibilities:**
- Voice output (TTS with provider abstraction)
- Text output (terminal, chat, file)
- HUD (holographic heads-up display)
- System status (phase indicator, tool activity, connected services)
- Diagnostics (live debug panel)
- Notifications

**Key interfaces:**
```
IInterface:
  speak(text: string): Promise<void>
  display(content: DisplayContent): void
  setPhase(phase: Phase): void
  setStatus(status: StatusUpdate): void

DisplayContent:
  type: 'panel' | 'blade' | 'notification'
  title: string
  content: string | object
  hold: 'turn' | 'sticky' | 'permanent'
  priority: 'low' | 'normal' | 'high'
```

---

### Layer 12: SECURITY

Security is a cross-cutting concern, not a layer that can be added later.

**Responsibilities:**
- Least privilege (every component gets minimum required permissions)
- Permission levels (read-only, idempotent, effectful, destructive)
- Confirmation policies (which actions require user confirmation)
- Secrets isolation (secrets never in source, never in logs)
- Sandboxing (tool execution in restricted environment where possible)
- Audit logs (immutable record of all effectful actions)
- Network restrictions (SSRF guard, allowlists)
- Sensitive operation protection (financial, personal data, destructive)

**Permission levels:**
```
Level 0 — READ_ONLY:     No confirmation, no audit, always allowed
Level 1 — IDEMPOTENT:    No confirmation, audit log, allowed by policy
Level 2 — EFFECTFUL:     Confirmation optional (policy), audit log, requires permission
Level 3 — DESTRUCTIVE:   Explicit confirmation required, audit log, requires elevated permission
Level 4 — CRITICAL:      Two-factor confirmation, audit log, requires admin permission
```

**Confirmation policy:**
- Configured per tool, per context, per user preference
- Voice confirmation: "Shall I proceed?" + "Yes" / "No"
- Timeout: if no confirmation within N seconds, abort
- Override: user can pre-approve categories of actions

**Audit log schema:**
```
AuditEntry:
  id: string
  timestamp: Date
  trace_id: string
  tool_id: string
  effect_level: EffectLevel
  inputs: object              // sanitised (no secrets)
  result: 'success' | 'failure' | 'denied' | 'cancelled'
  actor: string               // 'user' | 'jarvis' | agent_id
  duration_ms: number
```
