# Cross-Reference Comparison Matrix — UPDATED FROM REAL SOURCE READING

## Repository Identity Clarification

| Repository URL | What it actually is | Language | Domain |
|---|---|---|---|
| `adewaskar/jarvis.git` | Exact copy of frinod holographic voice assistant | TypeScript/Node.js | Voice assistant + HUD |
| `frinod/Jarvis.git` | Python AI trading assistant with full AI Cognition Runtime | Python/FastAPI | Trading + AI runtime |
| `reference-jarvis/` (local) | Same as adewaskar — holographic voice assistant | TypeScript/Node.js | Voice assistant + HUD |

The two distinct codebases are:
1. **Voice assistant** (TypeScript/React/Node.js bridge) — studied from `reference-jarvis/` and confirmed identical in `reference-adewaskar-jarvis/`
2. **Python AI runtime** (FastAPI + AI Cognition Runtime) — studied from `reference-frinod-jarvis/`

---

## Full Comparison Matrix

| REFERENCE | COMPONENT | IMPLEMENTATION | STRENGTH | WEAKNESS | KEEP IDEA | NEW JARVIS DESIGN |
|---|---|---|---|---|---|---|
| **Voice Assistant (TS)** | Architecture | Browser SPA + Node bridge, WebSocket | Clean face/brain separation | Single provider (Anthropic only) | YES | Python backend + TS frontend, provider-agnostic |
| **Voice Assistant (TS)** | Phase machine | 8 phases: offline→boot→dormant→waking→listening→thinking→tooling→speaking | Complete lifecycle, drives all UI | UI-only, no domain state | YES | Kernel phase machine, same states |
| **Voice Assistant (TS)** | Brain abstraction | `brain.ts` binary switch (bridge/direct) | Hides backend from App | Only two options, no routing | PARTIAL | Full provider mesh behind IProvider |
| **Voice Assistant (TS)** | Voice loop | Continuous VAD, utterance assembler, echo filter, barge-in | Best-in-class voice UX | Anthropic-specific bridge | YES | Adopt voice pipeline, provider-agnostic |
| **Voice Assistant (TS)** | VAD | Energy-based local WASM | Instant, enables barge-in | Energy-only | YES | VAD as perception module |
| **Voice Assistant (TS)** | Utterance assembler | `makeAssembler` + `holdFor()` | Prevents mid-sentence endpointing | Fixed thresholds | YES | Configurable assembler in perception layer |
| **Voice Assistant (TS)** | Echo cancellation | Bag-of-words comparison | Works without AEC hardware | Heuristic | YES | Echo filter module, improve with ML later |
| **Voice Assistant (TS)** | Wake word | Porcupine WASM / browser SpeechRecognition | Offline option | Porcupine needs paid key | YES | Pluggable wake word module |
| **Voice Assistant (TS)** | STT | ElevenLabs Scribe / browser fallback | Auto-selects, graceful degradation | Two tiers only | YES | STT provider interface |
| **Voice Assistant (TS)** | TTS | ElevenLabs / Kokoro / browser | Three-tier fallback | Kokoro too slow | YES | TTS provider interface |
| **Voice Assistant (TS)** | Permission gate | `decideTool()` verb regex + allowlists | Default-deny, practical | Regex-based, no audit log | PARTIAL | Metadata-driven policy + audit log |
| **Voice Assistant (TS)** | Turn correlation | Turn IDs on every WebSocket frame | Prevents stale answer cross-talk | — | YES | Trace IDs on all events |
| **Voice Assistant (TS)** | Barge-in settle | 400ms settle cap + `turnFinished()` promise | Prevents answer cross-talk | Fragile timing | YES | Adopt settle pattern |
| **Voice Assistant (TS)** | HUD | `.hud-*` design system, panels + blades | Flexible, model-authored | No layout constraints | YES | Adopt design system |
| **Voice Assistant (TS)** | SSRF guard | `net.mjs` vetTarget() | Prevents LAN/metadata access | Only on proxy endpoints | YES | SSRF guard on ALL outbound requests |
| **Voice Assistant (TS)** | Media proxy | `/img`, `/media`, `/page` endpoints | Hotlink bypass, privacy, CSP | SSRF risk if guard fails | YES | Adopt proxy pattern |
| **Voice Assistant (TS)** | Camera | Browser → bridge request/reply via WS | Clean separation | No frame storage | YES | Vision module with rolling buffer |
| **Voice Assistant (TS)** | Browser automation | Chrome extension native socket | Real browser, real sessions | macOS-only socket path | YES | Browser tool with abstraction |
| **Voice Assistant (TS)** | Memory | None (session only) | Simple | Lost on socket drop | NO | Full memory system |
| **Voice Assistant (TS)** | Tests | None | — | Zero coverage | NO | Tests alongside every module |
| **Python AI Runtime** | LLMProvider ABC | `LLMProvider` ABC + `OpenAICompatibleProvider` | One class covers OpenAI/Groq/DeepSeek/OpenRouter/NVIDIA NIM | No health checks | YES | Adopt exactly. Foundation of provider mesh |
| **Python AI Runtime** | LLMGateway | Priority registry, retry, fallback chain, cancellation, metrics callbacks | Production-grade, fully typed | No health checks, no cost tracking | YES | Adopt + add health checks + cost tracking |
| **Python AI Runtime** | Brain | Goal lifecycle, DecisionRecord, Reflection, SessionState, BrainCapabilities | Domain-agnostic, injectable, audit trail | Not yet primary execution path | YES | Adopt Goal-based design |
| **Python AI Runtime** | ShortTermMemory | `deque(maxlen=50)` ring buffer, MemoryEntry with importance | Fast, session-scoped, importance threshold | In-memory only | YES | Adopt as working memory |
| **Python AI Runtime** | LongTermMemory ABC | ABC + InMemoryLTM stub + QdrantMemory impl | Clean ABC, real Qdrant impl ready | Stub not production-ready | YES | Adopt ABC + SQLite impl (not Qdrant for Phase 1) |
| **Python AI Runtime** | EmbeddingService ABC | ABC + bag-of-words stub + SentenceTransformer impl | Clean ABC, real impl available | Stub is weak | YES | Adopt ABC + local Ollama embeddings |
| **Python AI Runtime** | HybridRetriever | RRF merge of dense + keyword, pluggable strategies | Best-practice RAG retrieval | SemanticCache not wired | YES | Adopt as default retrieval strategy |
| **Python AI Runtime** | ChainOfThought | 5-step chain, confidence from evidence, no LLM calls | Pure logic, fast, testable | Fixed 5 steps | YES | Adopt, make step count configurable |
| **Python AI Runtime** | BaseAgent | 7-method contract: can_handle/plan/execute/verify/confidence/explain/learn | Complete lifecycle, verify+retry loop | No parallel execution | YES | Adopt this exact contract |
| **Python AI Runtime** | RetryPolicy | Full framework: strategies, observer ABC, cancellation, typed exceptions | Production-grade, circuit breaker hook | No circuit breaker impl | YES | Adopt wholesale, add circuit breaker |
| **Python AI Runtime** | ControlPlane | Intent classify → parallel evidence gather → human-gate effectful | asyncio.gather, clear read/write separation | Domain-specific (trading) | YES (pattern) | Adopt pattern, domain-agnostic |
| **Python AI Runtime** | Config Kernel | Typed Pydantic settings, per-operation RetryPolicy, exception hierarchy | Fully typed, validated at startup | Python 3.7.9 constraints | YES | Adopt Pydantic settings, Python 3.11+ |
| **Python AI Runtime** | Infrastructure Kernel | DI, Event Bus, Lifecycle, Service Registry, Plugin Loader, frozen | Complete, stable foundation | Complexity for Phase 1 | YES (phased) | Start with Event Bus + Lifecycle |
| **Python AI Runtime** | RBAC tool registry | `allowed_roles` per tool, enforced at call time | Right model for tool permissions | No effect-level metadata | YES | Adopt RBAC + add effect-level metadata |
| **Python AI Runtime** | TestDomainAgnosticism | Mandatory test class in every AI runtime test file | Enforces domain agnosticism | Requires discipline | YES | Adopt as mandatory test pattern |
| **Python AI Runtime** | Wildcard CORS | `allow_origins=["*"]` | — | Security vulnerability | NO | Allowlist only |
| **Python AI Runtime** | Dual LLM layers | LLMRouter + LLMGateway both exist | — | Duplicate orchestrators | NO | One gateway only |

---

## Extracted Architectural Patterns (Complete List)

### From Voice Assistant (TypeScript)

**P1 — Continuous Event Loop**: Voice loop runs always. VAD detects speech onset and triggers barge-in immediately. Never sequential.

**P2 — Turn Correlation**: Every WebSocket frame carries a turn ID. Stale answers from superseded turns are discarded by the client.

**P3 — Default-Deny Permissions**: Effectful actions denied unless explicitly permitted. Decision made in policy, not at runtime.

**P4 — Graceful Degradation**: Every capability with external dependency has a fallback. TTS: ElevenLabs → Kokoro → browser. STT: ElevenLabs → browser.

**P5 — Utterance Assembly**: Raw VAD segments are not utterances. Accumulate until text looks finished AND room is quiet.

**P6 — Echo Cancellation**: Bag-of-words comparison between heard text and currently-spoken TTS text. Override words always pass through.

**P7 — In-Process MCP Servers**: Internal capabilities (HUD, UI, camera) exposed as MCP servers. Model uses same tool interface for everything.

**P8 — SSRF Guard on All Outbound**: Any component fetching URLs on behalf of the model must validate against private IP blocklist.

**P9 — Barge-In Settle**: After interrupt, wait for `turnFinished()` promise before delivering next question. Prevents answer cross-talk.

**P10 — Observability via Window Proxy**: `window.__jarvis` and `window.__voice` expose live state in dev. Extend to structured telemetry in production.

### From Python AI Runtime

**P11 — OpenAI-Compatible Provider Pattern**: One `OpenAICompatibleProvider(key, model, base_url)` covers OpenAI, Groq, DeepSeek, OpenRouter, NVIDIA NIM. No separate SDK per provider.

**P12 — Priority-Based Fallback Gateway**: Register providers with integer priorities. On failure, walk fallback chain. Caller never knows which provider answered.

**P13 — Domain Agnosticism Enforced by Tests**: `TestDomainAgnosticism` class mandatory in every AI runtime test. Domain data in `metadata: Dict[str, Any]` only.

**P14 — Hybrid Retrieval with RRF**: Combine dense (vector) + keyword retrieval using Reciprocal Rank Fusion (k=60). Best-practice RAG.

**P15 — Confidence Aggregation**: Aggregate confidence from reasoner + skills + tools with configurable weights. Retry penalty per attempt.

**P16 — Control Plane Evidence Gathering**: Classify intent (no LLM) → gather evidence in parallel → inject into system prompt → gate effectful actions.

**P17 — Typed Exception Hierarchy**: Define exception types per domain. Wire to retry policy `retryable_on`/`no_retry_on`. Makes retry behaviour explicit and testable.

**P18 — Kernel Freeze with ACP**: Infrastructure kernel frozen after initial build. Changes require Architecture Change Proposal. Prevents kernel bloat.

**P19 — Goal-Based Brain**: Every request creates a Goal with lifecycle (PENDING→ACTIVE→COMPLETED/FAILED). Brain owns Goals, not the orchestrator.

**P20 — Reflection as Pure Logic**: Post-execution analysis produces ActionItems. No LLM calls. Fast, testable, deterministic.

---

## Risks and Anti-Patterns (Complete List)

| # | Anti-Pattern | Source | Risk | Mitigation |
|---|---|---|---|---|
| 1 | Provider lock-in | Voice assistant | Fragility when provider changes | IProvider ABC, never import SDK in business logic |
| 2 | Duplicate orchestrators | Both | Split-brain, duplicate logic | ONE execution path |
| 3 | Regex-based permission gates | Voice assistant | False positives/negatives | Explicit tool metadata with effect_level |
| 4 | No memory | Voice assistant | Context lost on reconnect | Persistent memory system |
| 5 | Sequential voice loop | Ecosystem | No barge-in possible | Continuous event-driven loop |
| 6 | Hard-coded system prompts | Both | Cannot personalise or update | Config-driven persona |
| 7 | No tests | Voice assistant | Every change is a gamble | Tests alongside every module |
| 8 | Secrets in env vars only | Both | Visible to all processes | OS keychain or vault |
| 9 | Monolithic bridge/orchestrator | Both | Unmaintainable at scale | Layered architecture |
| 10 | No audit log | Both | No record of effectful actions | Append-only audit log |
| 11 | Wildcard CORS | Python AI runtime | Any origin can call API | Allowlist only |
| 12 | Dual LLM layers | Python AI runtime | Duplicate orchestrators | One gateway only |
| 13 | Python 3.7.9 | Python AI runtime | Missing 3.10+ features | Python 3.11+ |
| 14 | AI runtime not primary path | Python AI runtime | Brain/agents built but bypassed | Wire AI runtime as the only path from day one |
