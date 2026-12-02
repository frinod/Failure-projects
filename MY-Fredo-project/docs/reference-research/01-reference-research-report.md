# Reference Repository Research Report — REAL SOURCE ANALYSIS

**Status**: All three sources read from actual cloned source code. No inference.

---

## Critical Discovery: What the Three References Actually Are

Before any analysis, the identity of each repository must be stated clearly because it is not what the names suggest.

### Reference 1: `adewaskar/jarvis` (github.com/adewaskar/jarvis.git)
**What it actually is**: An exact copy of the frinod holographic voice assistant (TypeScript/React/Node.js bridge). The repository at `adewaskar/jarvis` contains the identical codebase — same `bridge/server.mjs`, same `src/lib/brain.ts`, same `src/store.ts`, same `src/App.tsx`, same package.json, same README. The commit history confirms it is a fork/mirror of the same project. There is no separate "adewaskar" implementation to study.

**Confirmed by**: `git remote -v` shows `https://github.com/adewaskar/jarvis.git`, and the file tree is byte-for-byte identical to `reference-jarvis/`.

### Reference 2: `frinod/Jarvis` (github.com/frinod/Jarvis.git)
**What it actually is**: A completely different project from the holographic voice assistant. This is a **Python/FastAPI AI trading assistant** — JARVIS OS — with a full AI Cognition Runtime (Brain, Memory, Reasoning, Agents, Perception, Prediction), a Next.js trading dashboard frontend, XGBoost forecasting, paper trading engine, and 1459+ passing tests across 7 development phases.

**This is the most architecturally sophisticated reference and was previously misidentified.**

### Reference 3: `reference-jarvis/` (local copy, same as adewaskar)
The holographic voice assistant already studied in depth. MIT licensed. TypeScript/React/Node.js.

---

## Deep Analysis: frinod/Jarvis Python Trading AI (reference-frinod-jarvis)

### What it is
A full-stack AI-powered trading assistant for the Indian stock market (NSE/BSE). Python 3.7.9 backend (FastAPI + uvicorn), Next.js 13 frontend. The backend contains a complete AI Cognition Runtime built over 7 development phases with 1459 tests.

### Architecture

```
Next.js Frontend (port 3000)
    │  HTTP / WebSocket
    ▼
FastAPI Backend (port 8000)
    │
    ├── AI Cognition Runtime (app/ai/)
    │       Brain → Coordinator → ExecutionEngine
    │       Memory (STM ring + LTM + Embeddings)
    │       Reasoning (ChainOfThought + Reflection)
    │       Agents (Analyst / Researcher / Trader / Planner)
    │       Perception (Market / News / Sentiment)
    │       Prediction (Features / Forecasting / Confidence)
    │       RAG (Retriever / Reranker / SemanticCache)
    │       XAI (SHAP explainer / ExplanationFormatter)
    │       Learning (FeedbackCollector / ModelEvaluator)
    │
    ├── Infrastructure Kernel (app/core/)
    │       DI Container, Event Bus, Lifecycle Manager
    │       Service Registry, Plugin Loader
    │       Task Queue, Scheduler, Worker Pool
    │       Health Monitor, Metrics Engine
    │
    ├── Configuration Kernel (app/config/)
    │       Typed Pydantic settings: App, AI, Market, Risk, Broker, Cache, Logging
    │
    ├── LLM Layer (app/core/llm.py)
    │       LLMProvider ABC
    │       OpenAICompatibleProvider (OpenAI, Groq, DeepSeek, OpenRouter)
    │       GeminiProvider
    │       OllamaProvider
    │       LLMRouter (priority-based, named providers)
    │
    ├── LLMGateway (app/ai/runtime/llm_gateway.py)
    │       Provider registry with priority ordering
    │       Retry with RetryPolicy (exponential jitter)
    │       Fallback chain across all registered providers
    │       Cancellation via asyncio.Event
    │       Metrics callbacks (GatewayMetricsCollector ABC)
    │
    ├── Orchestrator (app/core/orchestrator.py)
    │       JarvisOrchestrator — top-level request handler
    │       Intent pre-classification (no LLM)
    │       Live context fetching (stock TA, weather, gold, news)
    │       Control plane evidence gathering
    │       System prompt assembly
    │       Streaming and non-streaming response paths
    │       Smart fallback (keyword-based, no LLM required)
    │
    ├── Market Data (app/market_data/)
    │       YahooFinanceProvider (primary)
    │       AngelOneProvider (live tick feed, optional)
    │       TTL cache, validator
    │
    └── API Layer (app/api/)
            /chat, /ws/chat, /paper/*, /forecast/*, /ta/*, /stocks/*
```

### Entry Points

- `uvicorn app.main:app --reload --port 8000` — backend
- `npm run dev` — frontend (port 3000)
- `start-jarvis.bat` — Windows launcher

### Startup Sequence (app/main.py)

1. FastAPI app created with CORS middleware
2. `@app.on_event("startup")` fires:
   - `JarvisOrchestrator` instantiated (wires all subsystems)
   - Market data layer initialised (Angel One primary, Yahoo fallback)
   - Angel One WebSocket tick feed started (if credentials present)
   - Price alert engine started
   - LLMGateway built
   - Providers registered in priority order: OpenRouter → Groq → Gemini → DeepSeek → OpenAI → Ollama
   - AIRuntime wired to orchestrator
3. If no provider configured: keyword fallback mode (still functional)

### LLM Provider System (app/core/llm.py + app/ai/runtime/llm_gateway.py)

**Two-layer design:**

**Layer 1 — LLMRouter** (app/core/llm.py): Simple named registry. `register(name, provider, default=True)`. `generate()` and `stream()` route to named or default provider. Used by the orchestrator directly.

**Layer 2 — LLMGateway** (app/ai/runtime/llm_gateway.py): Full production gateway.
- `register(name, provider, priority, default)` — priority-ordered registry
- `complete(request, cancel_event)` — retry with `RetryPolicy`, then fallback chain
- `stream(request, cancel_event)` — streaming with per-token cancellation check
- `_select_provider(preferred)` — priority chain: per-request override → default → highest-priority registered
- `_fallback_chain(exclude)` — all providers sorted by priority, excluding the failed one
- `GatewayMetricsCollector` ABC — extension point for metrics (no-op default)
- `LLMRequest` / `LLMResponse` — structured typed I/O, never raw strings

**Provider implementations** (all in app/core/llm.py):
- `OpenAICompatibleProvider` — works with OpenAI, Groq, DeepSeek, OpenRouter (same API shape, different base_url)
- `GeminiProvider` — Google Gemini with strict message alternation handling
- `OllamaProvider` — local Ollama models

**Key insight**: The OpenAI-compatible pattern means one provider class covers OpenAI, Groq, DeepSeek, and OpenRouter. NVIDIA NIM also uses this pattern.

### Brain (app/ai/brain/brain.py)

The Brain is the central cognitive controller. It owns Goals, Decision History, Session State, Reflection, and Confidence Aggregation. It does NOT execute the pipeline — it delegates to ExecutionEngine.

**Key structures:**
- `Goal` — one thing the user wants. Has status lifecycle: PENDING → ACTIVE → COMPLETED/FAILED/ABANDONED. `parent_goal_id` enables future GoalTree decomposition.
- `DecisionRecord` — audit trail entry for every Brain decision. `decision_source` identifies which component decided.
- `ReflectionResult` — post-execution analysis. Pure logic, no LLM calls. Produces `ActionItem` list.
- `SessionState` — Brain-owned session context. No separate SessionManager needed.
- `BrainCapabilities` — feature flags for progressive rollout.
- `ExecutionPolicySpec` — configures pipeline behaviour per goal. Confidence weights are here, not hardcoded.
- `MemoryScopeSpec` — how much memory to load per request.

**Collaborator ABCs** (all injectable, all have defaults):
- `BrainAgentSelector` — selects which agent handles a goal
- `BrainMemoryScope` — determines memory scope
- `BrainExecutionPolicy` — returns execution policy

**`Brain.process()` flow:**
1. Get/create session
2. Create Goal, activate it
3. Get execution policy, memory scope, agent assignment
4. Record decision
5. Delegate to `ExecutionEngine.run()`
6. Aggregate confidence from reasoner + skills + tools (weighted, configurable)
7. Complete goal, move to history
8. Reflect (pure logic, no LLM)
9. Update session state

**Domain agnosticism rule**: Brain contains zero domain knowledge. All domain data travels through `Goal.metadata` and `ExecutionContext.metadata`. Enforced by `TestDomainAgnosticism` test class in every Phase 6 test file.

### Memory System (app/ai/memory/)

**ShortTermMemory** (short_term.py):
- `deque(maxlen=50)` ring buffer
- `MemoryEntry`: id, content, role, importance (0-1), timestamp, session_id, embedding, metadata
- `add()`, `recent(n, session_id)`, `search(query, session_id, top_k)` — keyword search
- `ShortTermMemoryAdapter` bridges to `PipelineMemoryProvider` ABC for ExecutionEngine injection

**LongTermMemory** (long_term.py):
- ABC with `store()`, `search()`, `search_by_vector()`, `retrieve_by_id()`
- `InMemoryLongTermMemory` — dict-backed stub (Phase 7 replacement: Qdrant)
- Importance threshold: 0.6 (entries below this are not persisted)

**EmbeddingService** (embeddings.py):
- ABC with `encode()`, `similarity()`, `top_k()`
- `SimpleEmbeddingService` — bag-of-words cosine (Phase 7 replacement: SentenceTransformer)
- `SentenceTransformerEmbeddings` — real implementation (sentence-transformers library)

**QdrantMemory** (qdrant_memory.py):
- Real Qdrant vector store implementation (Phase 7)
- `search_by_vector()` with score threshold

### RAG System (app/ai/rag/)

**Retriever** (retriever.py):
- `RetrievalStrategy` ABC — pluggable
- `DenseRetriever` — vector similarity via LTM.search_by_vector()
- `KeywordRetriever` — BM25-style via LTM.search()
- `HybridRetriever` — Reciprocal Rank Fusion (RRF, k=60) of dense + keyword. Default strategy.
- `Retriever` facade — wraps strategy, never raises (Rule 11b)
- `RetrievalResult` — entries + metrics (dense_count, keyword_count, merged_count, latency_ms, cache_hit)

**ContextBuilder** (context_builder.py): Assembles retrieved entries into LLM context.

**SemanticCache** (semantic_cache.py): Caches retrieval results by query embedding similarity.

**Reranker** (reranker.py): Re-ranks retrieved entries by relevance.

### Reasoning Engine (app/ai/reasoning/)

**ChainOfThought** (chain.py):
- Builds 5-step reasoning chain from ExecutionContext (no LLM calls)
- Step 0: understand goal
- Step 1: assess memory context (memory_boost per entry, capped)
- Step 2: assess skill/tool results (evidence_boost, failure_penalty)
- Step 3: synthesise evidence
- Step 4: form conclusion with final confidence
- `ChainConfig` — all thresholds configurable
- `PipelineReasonerAdapter` bridges to ExecutionEngine

**Reflection** (reflection.py): Post-execution analysis. Pure logic.

**ReasoningPlanner** (planner.py): Intent detection (question/task/analysis/general). Sets `ctx.active_goal` and `ctx.intent_type`.

**DecisionTree** (decision_tree.py): Structured decision making.

**ReasoningLog** (reasoning_log.py): Persistent log of reasoning chains.

### Agent Framework (app/ai/agents/)

**BaseAgent** (base.py) — 7 abstract methods:
1. `can_handle(context) → bool` — fast, no I/O, used by Coordinator for selection
2. `plan(context) → AgentPlan` — decompose into steps
3. `execute(context) → AgentResult` — run full Thinking Pipeline
4. `verify(result) → VerificationResult` — self-check; `retry=True` triggers re-execution
5. `confidence(result) → float` — 0-1 score
6. `explain(result) → str` — human-readable explanation
7. `learn(result, outcome)` — store to LTM / feed Learning Engine

**Domain agents**: AnalystAgent, ResearcherAgent, TraderAgent, PlannerAgent

**AgentCollaboration** (collaboration.py): Multi-agent coordination.

**Domain agnosticism rule**: No trading/stock/RSI/MACD fields as first-class attributes. Domain data in `AgentResult.metadata` only.

### Resilience Layer (app/resilience/retry.py)

Full production retry framework:
- `RetryStrategy` enum: FIXED, LINEAR, EXPONENTIAL, EXPONENTIAL_JITTER, CUSTOM
- `RetryPolicy` dataclass: max_attempts, strategy, base_delay_s, max_delay_s, multiplier, jitter_pct, timeout_s, retryable_on, no_retry_on, delay_fn, observer, provider
- `RetryObserver` ABC: on_attempt, on_success, on_failure, on_exhausted — circuit breaker extension point
- `with_retry(policy, fn, *args, cancel_event, context)` — works with sync and async callables
- Pre-built policies: `PROVIDER_RETRY`, `LLM_RETRY`, `BROKER_RETRY`, `DEFAULT_RETRY`
- `RetryExhaustedError` — raised when all attempts exhausted

### Control Plane (app/core/control_plane.py)

`JarvisControlPlane.prepare()` — autonomous read-only intelligence planner:
1. Classify intent (no LLM, fast)
2. Gather evidence in parallel (`asyncio.gather`): forecast, market regime, MTF analysis, intraday
3. Assemble `ControlPlaneDecision` with evidence dict
4. Evidence injected into system prompt as compact JSON
5. Trade execution requires `requires_human_confirmation=True`

### Infrastructure Kernel (app/core/)

10 modules, all frozen (no new packages without Architecture Change Proposal):
- DI Container, Event Bus, Lifecycle Manager, Service Registry
- Plugin Loader, Task Queue, Scheduler, Worker Pool
- Health Monitor, Metrics Engine

### Configuration Kernel (app/config/)

Typed Pydantic settings loaded from environment variables:
- `AppSettings`, `AISettings`, `MarketSettings`, `RiskSettings`, `BrokerSettings`, `CacheSettings`, `LoggingSettings`
- `RetryPolicy` per operation type
- `exceptions.py` — typed exception hierarchy

### Testing Architecture

1459 tests across 7 phases. All pure unit tests — no network, no filesystem, no DB.
- `TestDomainAgnosticism` class mandatory in every Phase 6 test file
- One test file per component (SRP)
- No file exceeds ~300 lines

### Security

- JWT authentication via python-jose
- `SecurityManager` — token issue/verify/revoke
- `AIToolRegistry` — RBAC `allowed_roles` per tool, enforced at call time
- No secrets in source — all via `.env`
- `wildcard CORS` — **weakness**: `allow_origins=["*"]` in main.py

### Technical Debt (documented in ARCHITECTURE.md)

| Item | Priority | Phase |
|---|---|---|
| `InMemoryLongTermMemory` → Qdrant | High | 7 |
| `SimpleEmbeddingService` → SentenceTransformer | High | 7 |
| Sequential workflow → `asyncio.gather()` | Medium | 7 |
| `MockForecastingEngine` → real XGBoost | High | 7 |
| Python 3.7.9 → 3.11+ | Medium | 8 |
| SQLite → PostgreSQL (production) | Medium | 8 |
| Wildcard CORS → restricted origins | High | 8 |

---

## Deep Analysis: adewaskar/jarvis = frinod holographic voice assistant

This is the same codebase as `reference-jarvis/`. The full analysis is in the original research report. Key facts confirmed by reading the actual source:

- `bridge/server.mjs` — Node.js WebSocket + HTTP server, Claude Agent SDK, `decideTool()` permission gate
- `src/lib/brain.ts` — binary switch: bridge path vs direct Anthropic API path
- `src/lib/voice.ts` — continuous VAD loop, utterance assembler, echo filter, barge-in
- `src/store.ts` — Zustand phase machine (offline→boot→dormant→listening→thinking→tooling→speaking)
- `src/config.ts` — all config from Vite env vars, MCP server list, system prompt
- Provider: Anthropic Claude only (claude-opus-5 default)
- No memory persistence
- No tests
- MIT licence

---

## Updated Comparison Matrix

| REFERENCE | COMPONENT | IMPLEMENTATION | STRENGTH | WEAKNESS | KEEP IDEA | NEW JARVIS DESIGN |
|---|---|---|---|---|---|---|
| frinod/Jarvis (Python) | LLM Provider ABC | `LLMProvider` ABC + `OpenAICompatibleProvider` | One class covers OpenAI/Groq/DeepSeek/OpenRouter/NVIDIA NIM | No health checks, no latency tracking | YES | Adopt this pattern exactly. `IProvider` ABC, `OpenAICompatibleProvider` reused for all OpenAI-compatible APIs |
| frinod/Jarvis (Python) | LLMGateway | Priority registry, retry, fallback chain, cancellation, metrics callbacks | Production-grade, fully typed, extensible | No health checks, no cost tracking | YES | Adopt and extend with health checks + cost tracking |
| frinod/Jarvis (Python) | Brain | Goal lifecycle, DecisionRecord, Reflection, SessionState, BrainCapabilities flags | Domain-agnostic, fully injectable collaborators, audit trail | Not yet connected to real agent routing | YES | Adopt this design. Goal-based, domain-agnostic, injectable |
| frinod/Jarvis (Python) | Memory | STM ring buffer + LTM ABC + Embedding ABC + Qdrant impl | Clean ABCs, real Qdrant impl ready, importance threshold | STM is in-memory only, no episodic persistence yet | YES | Adopt STM ring buffer + LTM ABC. Add episodic (SQLite) layer |
| frinod/Jarvis (Python) | RAG | HybridRetriever (RRF), DenseRetriever, KeywordRetriever, SemanticCache | RRF is best-practice hybrid retrieval, pluggable strategies | SemanticCache not yet wired to main path | YES | Adopt HybridRetriever with RRF. Wire SemanticCache |
| frinod/Jarvis (Python) | ChainOfThought | 5-step chain, confidence from evidence, no LLM calls | Pure logic, fast, testable, configurable thresholds | Fixed 5 steps, no dynamic depth | YES | Adopt. Make step count configurable |
| frinod/Jarvis (Python) | BaseAgent | 7-method contract: can_handle/plan/execute/verify/confidence/explain/learn | Complete lifecycle, verify+retry loop, learn hook | No parallel execution yet | YES | Adopt this exact contract |
| frinod/Jarvis (Python) | RetryPolicy | Full retry framework: strategies, observer ABC, cancellation, typed exceptions | Production-grade, circuit breaker extension point built in | No circuit breaker implementation yet | YES | Adopt wholesale. Add circuit breaker |
| frinod/Jarvis (Python) | ControlPlane | Intent classification + parallel evidence gathering + human-gated actions | asyncio.gather for parallel fetches, clear read/write separation | Domain-specific (trading) | YES (pattern) | Adopt the pattern: classify intent → gather evidence in parallel → gate effectful actions |
| frinod/Jarvis (Python) | Config Kernel | Typed Pydantic settings, per-operation RetryPolicy, exception hierarchy | Fully typed, validated at startup, no runtime surprises | Python 3.7.9 compatibility constraints | YES | Adopt Pydantic settings pattern, upgrade to 3.11+ |
| frinod/Jarvis (Python) | Infrastructure Kernel | DI, Event Bus, Lifecycle, Service Registry, Plugin Loader | Complete kernel, frozen (ACP required for changes) | Complexity for Phase 1 | YES (phased) | Adopt kernel pattern. Start with Event Bus + Lifecycle. Add DI/plugins later |
| frinod/Jarvis (Python) | Security | JWT, RBAC per tool, no secrets in source | RBAC on tools is the right model | Wildcard CORS is a real vulnerability | YES (fix CORS) | Adopt RBAC tool registry. Fix CORS to allowlist |
| frinod/Jarvis (Python) | Testing | 1459 tests, TestDomainAgnosticism mandatory, pure unit tests | High coverage, domain agnosticism enforced by tests | Python 3.7.9 limits some patterns | YES | Adopt TestDomainAgnosticism pattern. All tests pure unit |
| adewaskar/jarvis (TS) | Voice pipeline | Continuous VAD, utterance assembler, echo filter, barge-in | Best-in-class voice UX, proven in production | Anthropic-only | YES | Adopt voice pipeline design. Provider-agnostic |
| adewaskar/jarvis (TS) | Permission gate | `decideTool()` default-deny, verb heuristics, allowlists | Practical, works without metadata | Regex-based, no audit log | PARTIAL | Replace with metadata-driven policy + audit log |
| adewaskar/jarvis (TS) | HUD | `.hud-*` design system, panels + blades, DOMPurify | Proven, flexible, model-authored | No layout constraints | YES | Adopt design system |
| adewaskar/jarvis (TS) | Bridge protocol | WebSocket with turn IDs, barge-in settle, idle timeout | Solves real concurrency problems | Anthropic SDK specific | YES (pattern) | Adopt turn ID correlation, settle pattern, idle timeout |

---

## New Architectural Patterns Extracted from Real Source

### Pattern 11: OpenAI-Compatible Provider Abstraction (from frinod Python)

One `OpenAICompatibleProvider` class with a configurable `base_url` covers OpenAI, Groq, DeepSeek, OpenRouter, and NVIDIA NIM. This is the most practical multi-provider pattern available — no separate SDK per provider, just a different URL and key.

```python
# One class, four providers:
OpenAICompatibleProvider(groq_key, "llama-3.3-70b", "https://api.groq.com/openai/v1")
OpenAICompatibleProvider(nvidia_key, "llama-3.1-8b", "https://integrate.api.nvidia.com/v1")
OpenAICompatibleProvider(openrouter_key, "qwen/qwen3.8-27b:free", "https://openrouter.ai/api/v1")
```

**Adopt**: Yes. This is the foundation of the provider mesh.

### Pattern 12: Priority-Based Fallback Gateway (from frinod Python)

The `LLMGateway` registers providers with integer priorities. On failure, it walks the fallback chain in priority order. The caller never knows which provider answered. Cancellation is threaded through via `asyncio.Event`.

**Adopt**: Yes. This is the execution layer of the provider mesh.

### Pattern 13: Domain Agnosticism Enforced by Tests (from frinod Python)

Every agent test file contains a `TestDomainAgnosticism` class that asserts no domain-specific fields (stock symbols, RSI values, etc.) appear as first-class attributes on domain-agnostic components. Domain data lives in `metadata: Dict[str, Any]` only.

**Adopt**: Yes. This is how you keep the AI runtime reusable across domains.

### Pattern 14: Hybrid Retrieval with RRF (from frinod Python)

The `HybridRetriever` combines dense (vector) and keyword retrieval using Reciprocal Rank Fusion (RRF, k=60). Entries appearing in both result sets score higher. This is the current best-practice for RAG retrieval.

**Adopt**: Yes. Use as the default retrieval strategy for semantic memory.

### Pattern 15: Confidence Aggregation from Multiple Sources (from frinod Python)

The Brain aggregates confidence from three sources with configurable weights: reasoner (0.5), skills (0.2), tools (0.2). Each retry subtracts a penalty (0.05). This gives a principled confidence score that reflects actual execution quality.

**Adopt**: Yes. Use in the execution engine's result synthesis.

### Pattern 16: Control Plane Evidence Gathering (from frinod Python)

Before calling the LLM, the control plane classifies intent (no LLM, fast), then gathers relevant evidence in parallel (`asyncio.gather`). The evidence is injected into the system prompt as a compact JSON block. Effectful actions are flagged `requires_human_confirmation=True` before any execution.

**Adopt**: Yes. This is the right architecture for grounding LLM responses in real data.

### Pattern 17: Typed Exception Hierarchy (from frinod Python)

`app/config/exceptions.py` defines a typed exception hierarchy: `MarketDataError`, `RateLimitError`, `AuthenticationError`, `LLMTimeoutError`, etc. The retry policy's `retryable_on` and `no_retry_on` fields reference these types, making retry behaviour explicit and testable.

**Adopt**: Yes. Define a JARVIS exception hierarchy. Wire to retry policies.

### Pattern 18: Kernel Freeze with ACP (from frinod Python)

The infrastructure kernel (`app/core/`) is frozen — no new packages without an Architecture Change Proposal. This prevents the kernel from growing unbounded and keeps it stable as the foundation.

**Adopt**: Yes. The JARVIS kernel is frozen after Phase 1. Changes require explicit ADR.

---

## Risks and Anti-Patterns (Updated)

### Anti-Pattern 11: Wildcard CORS (from frinod Python)
`allow_origins=["*"]` in `app/main.py` means any origin can call the API. For a local personal assistant this is low risk, but it is wrong by default and must be fixed before any network exposure.

**Mitigation**: Allowlist of trusted origins, same as the WebSocket origin check in the voice assistant.

### Anti-Pattern 12: Two Parallel LLM Layers (from frinod Python)
The frinod Python project has both `LLMRouter` (simple) and `LLMGateway` (full). The orchestrator uses both. The comment in `main.py` says "normal chat routes via orchestrator._call_runtime() -> gateway.complete() directly. Brain/ExecutionEngine/agents are initialized but not yet active in the normal chat path." The AI Cognition Runtime is built but not yet the primary execution path.

**Mitigation**: In our new JARVIS, there is ONE execution path. The gateway is the only LLM caller. No parallel router.

### Anti-Pattern 13: Python 3.7.9 Constraint (from frinod Python)
The frinod project targets Python 3.7.9 for compatibility reasons. This prevents use of `asyncio.TaskGroup`, `match` statements, `tomllib`, and other 3.10+ features.

**Mitigation**: Our new JARVIS targets Python 3.11+. No legacy compatibility constraints.
