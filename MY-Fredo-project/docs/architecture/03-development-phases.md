# Development Phases and Acceptance Criteria

## Phase Overview

```
Phase 1 — Kernel + Transport + Basic Voice
Phase 2 — Provider Mesh + Brain + Memory
Phase 3 — Execution Engine + Tool OS
Phase 4 — Perception (full) + HUD Interface
Phase 5 — Agent System + Planning
Phase 6 — Device Control + External Services
Phase 7 — Hardening + Observability + Production
```

Each phase builds on the previous. No phase begins until the previous phase's acceptance criteria are met.

---

## Phase 1 — Kernel + Transport + Basic Voice

**Goal**: A working voice assistant that can hear you, think, and respond. No tools, no memory, no HUD. Just the conversation loop.

**Scope:**
- Kernel: lifecycle, config, event bus, logging
- Transport: WebSocket server, HTTP server, origin validation
- Perception: microphone, VAD, wake word, STT (browser fallback), TTS (browser fallback), utterance assembly, echo filter
- Provider Mesh: one provider (NVIDIA NIM or Google Gemini free tier)
- Brain: basic intent recognition, conversation context (in-memory)
- Interface: minimal React frontend, phase indicator, transcript

**Acceptance Criteria:**

1. `python -m jarvis` starts the backend without errors.
2. The frontend loads at `http://localhost:5173`.
3. Saying "Hey Jarvis" wakes the assistant (wake word detected).
4. A spoken question produces a spoken answer within 5 seconds.
5. Barge-in works: speaking while JARVIS is talking stops him immediately.
6. The conversation loop continues for at least 10 turns without crashing.
7. Disconnecting and reconnecting the WebSocket does not crash the backend.
8. All unit tests pass (`pytest jarvis/kernel/ jarvis/transport/ jarvis/perception/`).
9. No API keys appear in any log output.
10. The backend starts with zero configured API keys (degrades to browser STT/TTS).

**Dependencies:**
- Python 3.11+
- FastAPI + uvicorn
- One free AI provider (NVIDIA NIM or Google Gemini)
- Browser with WebAudio + SpeechRecognition (Chrome/Edge)

---

## Phase 2 — Provider Mesh + Brain + Memory

**Goal**: Multi-provider AI with fallback, persistent conversation memory, and improved reasoning.

**Scope:**
- Provider Mesh: full registry, routing, health checks, fallback, cost tracking
- Providers: NVIDIA NIM, Google Gemini, OpenRouter, Ollama (local)
- Brain: improved intent recognition, planning stubs, persona from config
- Memory: working memory, episodic memory (SQLite), user preferences
- Embeddings: local (Ollama nomic-embed-text) or NVIDIA NIM

**Acceptance Criteria:**

1. Provider mesh routes requests to the best available provider.
2. If the primary provider is down, fallback to the next provider within 2 seconds.
3. Cost tracking: each turn logs estimated token cost.
4. Conversation history persists across backend restarts.
5. User preferences (e.g., preferred voice, name) persist across sessions.
6. Semantic search over past conversations returns relevant results.
7. The system works with zero paid API keys (NVIDIA NIM + Ollama).
8. All unit tests pass for providers, brain, memory modules.
9. Provider health checks run every 60 seconds and update routing.
10. Budget cap: if a turn would exceed `MAX_TURN_COST_USD`, use a cheaper model.

**Dependencies:**
- SQLite with sqlite-vec extension (vector search)
- Ollama (optional, for local models + embeddings)
- NVIDIA NIM API key (free tier)

---

## Phase 3 — Execution Engine + Tool OS

**Goal**: JARVIS can execute tools: search the web, read files, run commands, call APIs.

**Scope:**
- Execution Engine: plan execution, retry policies, verification, audit log
- Security: permission policy engine, confirmation flow, SSRF guard
- Tools: filesystem (read), web search, HTTP client, terminal (read-only by default)
- Tool registry: metadata schema, permission enforcement

**Acceptance Criteria:**

1. "Search for X" triggers a web search and returns results.
2. "Read the file at path X" reads the file (within allowed roots).
3. "Run command X" executes in a sandboxed shell (read-only by default).
4. All tool calls are validated against their input schema before execution.
5. SSRF guard blocks requests to private IP ranges.
6. Effectful tools are denied when `ALLOW_WRITES=false` (default).
7. Audit log records all LEVEL 2+ tool executions.
8. A tool that fails does not crash the conversation.
9. Retry: transient failures retry up to 3 times with backoff.
10. All unit tests pass for execution, tools, security modules.

**Dependencies:**
- A web search provider (SerpAPI, Exa, or similar — free tier)
- SQLite audit log table

---

## Phase 4 — Perception (full) + HUD Interface

**Goal**: Full voice pipeline with ElevenLabs, camera support, and the holographic HUD.

**Scope:**
- Perception: ElevenLabs STT/TTS, Porcupine wake word, camera capture, OCR
- Interface: Three.js scene (reactor, particles), HUD panels, blades, boot sequence
- Transport: media proxy (SSRF-guarded), file serving endpoint
- UI tools: display, blade, ui_theme, ui_reactor, ui_orbit, ui_effect

**Acceptance Criteria:**

1. With ElevenLabs key: STT uses Scribe, TTS uses ElevenLabs Flash.
2. Without ElevenLabs key: falls back to browser STT/TTS automatically.
3. Porcupine wake word works offline (no network request on wake).
4. "Look at me" triggers camera capture and JARVIS describes what he sees.
5. HUD panels appear when JARVIS calls the display tool.
6. Blades open for articles, images, video.
7. "Make it red" changes the reactor colour.
8. Boot sequence plays on startup.
9. Remote images in panels are proxied through the backend (no direct browser fetch).
10. All unit tests pass for perception, interface modules.

**Dependencies:**
- ElevenLabs API key (optional, free tier)
- Picovoice access key (optional, free tier)
- Three.js, React Three Fiber

---

## Phase 5 — Agent System + Planning

**Goal**: Multi-step planning and specialist agent delegation.

**Scope:**
- Planner: multi-step plan generation, dependency resolution, risk assessment
- Agent System: agent registry, delegation, parallel execution, supervision
- Agents: ResearchAgent, CodeAgent (basic)
- Execution Engine: parallel step execution, rollback

**Acceptance Criteria:**

1. "Research X and write a summary" produces a multi-step plan.
2. The plan executes steps in dependency order.
3. Independent steps execute in parallel where safe.
4. A failed step triggers retry or graceful degradation.
5. The ResearchAgent can search, read pages, and synthesise a report.
6. The CodeAgent can write, explain, and review code.
7. Agent results are aggregated into a coherent response.
8. All unit tests pass for planner, agents modules.
9. Maximum plan depth: 10 steps (configurable).
10. Maximum parallel agents: 3 (configurable).

---

## Phase 6 — Device Control + External Services

**Goal**: Smart home, phone, and external service integration.

**Scope:**
- Device Control: Home Assistant integration, desktop notifications
- Tools: browser automation (Chrome extension), Git, documents
- External services: calendar, email (read-only by default)

**Acceptance Criteria:**

1. "Turn off the lights" sends a command to Home Assistant (if configured).
2. "Open my calendar" reads calendar events (read-only).
3. "Open GitHub" navigates the user's Chrome to GitHub.
4. Browser automation reads pages correctly (not just fetches).
5. All effectful device commands require `ALLOW_WRITES=true`.
6. All destructive commands require explicit voice confirmation.
7. All unit tests pass for devices, browser tool modules.

---

## Phase 7 — Hardening + Observability + Production

**Goal**: Production-ready: full test coverage, structured telemetry, performance tuning.

**Scope:**
- Telemetry: OpenTelemetry traces, metrics, exportable
- Performance: latency profiling, memory usage, startup time
- Security: penetration testing checklist, secrets audit
- Tests: integration tests, end-to-end conversation tests
- Documentation: complete API docs, deployment guide

**Acceptance Criteria:**

1. Test coverage ≥ 80% across all modules.
2. End-to-end test: 10-turn conversation with tool use completes without error.
3. Startup time < 3 seconds (backend ready to accept connections).
4. First response latency < 2 seconds (wake word to first spoken word).
5. Memory usage stable over 1-hour session (no leak).
6. All secrets pass audit (no keys in source, logs, or git history).
7. OpenTelemetry traces exportable to Jaeger or similar.
8. Deployment guide covers: local dev, Docker, and bare-metal.
9. No known SSRF vulnerabilities (checklist complete).
10. Graceful shutdown: all in-flight requests complete before exit.

---

## Dependency Strategy

### Python Backend

Package manager: `uv` (fast, modern) with `pyproject.toml`.

Core dependencies:
```
fastapi>=0.115
uvicorn[standard]>=0.32
websockets>=13
pydantic>=2.9
httpx>=0.28          # async HTTP client
sqlalchemy>=2.0      # ORM for SQLite
aiosqlite>=0.20      # async SQLite
python-dotenv>=1.0   # .env loading
structlog>=24.0      # structured logging
opentelemetry-sdk    # telemetry
```

AI provider SDKs (all optional, installed only if key is configured):
```
openai>=1.50         # OpenAI + NVIDIA NIM (OpenAI-compatible)
anthropic>=0.40      # Anthropic
google-generativeai  # Google Gemini
```

Voice:
```
elevenlabs>=1.0      # ElevenLabs STT/TTS (optional)
openai-whisper       # Local Whisper STT (optional)
```

Memory:
```
sqlite-vec           # Vector search in SQLite
numpy                # Embedding operations
```

### TypeScript Frontend

Package manager: `npm` with `package.json`.

Core dependencies:
```
react@19
react-dom@19
three@latest
@react-three/fiber
@react-three/drei
zustand@5
framer-motion
dompurify
vite@8
typescript@6
```

Voice (optional):
```
@picovoice/porcupine-web    # Offline wake word
@picovoice/web-voice-processor
kokoro-js                   # Local neural TTS
```

### Version Pinning Strategy

- Pin major versions in `pyproject.toml` and `package.json`.
- Use `uv lock` and `package-lock.json` for reproducible installs.
- Dependabot or Renovate for automated dependency updates.
- Never pin to exact versions in `pyproject.toml` (use `>=`); exact pins go in the lockfile.

---

## Test Strategy

### Unit Tests

- Every module has a `tests/` subdirectory.
- Tests use `pytest` (Python) and `vitest` (TypeScript).
- Pure functions are tested with direct inputs/outputs.
- Side-effectful functions use dependency injection and mocks.
- No real API calls in unit tests (all providers are mocked).

### Integration Tests

- `jarvis/tests/integration/` contains tests that exercise multiple layers together.
- Use a test SQLite database (in-memory or temp file).
- Use a mock provider that returns canned responses.
- Test the full conversation loop: input → brain → execution → response.

### End-to-End Tests

- Phase 7 only.
- Use a real (test) API key for one provider.
- Test a fixed set of conversation scenarios.
- Assert on response content, tool calls made, and audit log entries.

### What We Do NOT Test

- The AI model's output quality (non-deterministic).
- Third-party API behaviour (mock it instead).
- Browser-specific behaviour (manual testing + Playwright for critical paths).
