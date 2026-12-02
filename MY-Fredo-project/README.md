# JARVIS — Personal AI Operating System

> Architecture-first. Implementation pending review.

This repository contains the complete architecture specification for a new, original JARVIS personal AI operating system. No implementation code exists yet. Implementation begins only after this architecture has been reviewed and approved.

---

## What This Is

An extensible, capability-driven personal AI operating system designed to:

- Understand the user and reason about requests
- Use AI models and tools from multiple providers
- Control software and hardware
- Automate workflows
- Observe the environment through authorised sensors
- Maintain persistent memory across sessions
- Coordinate external services

---

## What This Is NOT

- A copy of frinod/Jarvis or any other reference implementation
- A provider-specific application (not built around any single AI provider)
- A trading system or financial application (see `MY Jarvis project/` for that)

---

## Architecture Documents

Read these in order:

1. [`docs/reference-research/01-reference-research-report.md`](docs/reference-research/01-reference-research-report.md) — Deep analysis of reference implementations
2. [`docs/reference-research/02-comparison-matrix.md`](docs/reference-research/02-comparison-matrix.md) — Cross-reference comparison and extracted patterns
3. [`docs/architecture/01-architecture-specification.md`](docs/architecture/01-architecture-specification.md) — Full architecture specification (12 layers)
4. [`docs/architecture/02-directory-structure.md`](docs/architecture/02-directory-structure.md) — Target directory structure
5. [`docs/architecture/03-development-phases.md`](docs/architecture/03-development-phases.md) — 7 development phases with acceptance criteria
6. [`docs/providers/01-provider-capability-matrix.md`](docs/providers/01-provider-capability-matrix.md) — AI provider matrix (free/paid, capabilities, fallback)
7. [`docs/security/01-security-architecture.md`](docs/security/01-security-architecture.md) — Security architecture and threat model
8. [`docs/tools/01-tool-model.md`](docs/tools/01-tool-model.md) — Tool model (metadata, permissions, effect levels)
9. [`docs/memory/01-memory-model.md`](docs/memory/01-memory-model.md) — Memory system (working, episodic, semantic)
10. [`docs/agents/01-agent-model.md`](docs/agents/01-agent-model.md) — Agent system specification
11. [`docs/perception/01-perception-layer.md`](docs/perception/01-perception-layer.md) — Perception layer (voice, camera, screen)
12. [`docs/adr/ADR-001-to-005.md`](docs/adr/ADR-001-to-005.md) — Architectural Decision Records

---

## Architecture Summary

### Execution Flow

```
USER INPUT
  → PERCEPTION (voice, camera, screen)
  → KERNEL (event bus, lifecycle, config)
  → BRAIN (intent, context, conversation)
  → PLANNER (multi-step decomposition)
  → PERMISSION CHECK (policy engine, confirmation)
  → EXECUTION ENGINE (tools, retries, verification)
  → TOOL REGISTRY → TOOL
  → MEMORY UPDATE
  → RESPONSE SYNTHESIS
  → INTERFACE (voice, HUD, text)
  → USER OUTPUT
```

### 12 Layers

| # | Layer | Responsibility |
|---|---|---|
| 1 | KERNEL | Lifecycle, config, event bus, logging, telemetry |
| 2 | PROVIDER MESH | AI provider registry, routing, fallback, cost |
| 3 | BRAIN | Intent, reasoning, conversation management |
| 4 | PLANNER | Multi-step planning, risk assessment |
| 5 | EXECUTION ENGINE | Plan execution, retries, verification |
| 6 | TOOL OS | Filesystem, terminal, browser, APIs, Git |
| 7 | PERCEPTION | Voice, wake word, STT, TTS, camera, OCR |
| 8 | MEMORY | Working, episodic, semantic, preferences |
| 9 | AGENT SYSTEM | Specialist agents, delegation, parallelism |
| 10 | DEVICE CONTROL | Smart home, phone, IoT, notifications |
| 11 | INTERFACE | HUD, voice output, text, diagnostics |
| 12 | SECURITY | Permissions, audit, SSRF, secrets, sandboxing |

### Technology Stack

**Backend**: Python 3.11+, FastAPI, asyncio, SQLite + sqlite-vec

**Frontend**: TypeScript, React 19, Three.js, Vite, Zustand

**AI Providers** (all optional, system degrades gracefully):
- NVIDIA NIM (free tier — primary for zero-cost bootstrap)
- Google Gemini (free tier — vision, long context)
- OpenRouter (free models — aggregator)
- Ollama (local — privacy, unlimited)
- Anthropic, OpenAI (paid — production quality)

**Voice**:
- STT: ElevenLabs Scribe → Whisper local → Browser SpeechRecognition
- TTS: ElevenLabs Flash → Browser speechSynthesis
- Wake word: Porcupine (offline) → Browser SpeechRecognition

---

## Development Phases

| Phase | Goal | Key Deliverable |
|---|---|---|
| 1 | Kernel + Transport + Basic Voice | Working voice conversation loop |
| 2 | Provider Mesh + Brain + Memory | Multi-provider AI, persistent memory |
| 3 | Execution Engine + Tool OS | Web search, filesystem, terminal tools |
| 4 | Perception (full) + HUD | ElevenLabs, camera, holographic display |
| 5 | Agent System + Planning | Multi-step plans, specialist agents |
| 6 | Device Control + External Services | Smart home, browser automation |
| 7 | Hardening + Observability | Production-ready, full test coverage |

---

## Key Design Decisions

1. **Capability-driven, not provider-driven**: AI providers are plugins behind interfaces. Business logic never imports a provider SDK.

2. **One authoritative execution path**: No duplicate orchestrators. The backend owns conversation state. The frontend is a pure view.

3. **Default-deny permissions**: Effectful actions are denied unless explicitly permitted. Voice is a poor interface for "are you sure?" — the decision is made in policy, not at runtime.

4. **Persistent memory**: Conversation history, user preferences, and learned facts persist across sessions in SQLite.

5. **Zero-cost bootstrap**: The system works with zero paid API keys using NVIDIA NIM free tier + Google Gemini free tier + Ollama local models.

6. **Security from day one**: SSRF guard, origin allowlist, audit log, secrets management, sandboxed tool execution — all designed in, not added later.

---

## Reference Sources — Real Source Analysis

All three references were cloned locally and read from actual source code. No inference.

### Critical Finding: Repository Identities

| URL | What it actually is |
|---|---|
| `adewaskar/jarvis.git` | **Exact copy** of the holographic voice assistant (TypeScript/Node.js) |
| `frinod/Jarvis.git` | **Completely different project** — Python AI trading assistant with full AI Cognition Runtime |
| `reference-jarvis/` (local) | Same as adewaskar — holographic voice assistant |

### What Was Studied

**Voice Assistant (TypeScript/React/Node.js)** — studied from `reference-jarvis/` and confirmed identical in `reference-adewaskar-jarvis/`. MIT licence. Key lessons: continuous voice loop, barge-in architecture, utterance assembly, echo cancellation, permission gate, HUD design system, WebSocket turn correlation, SSRF guard, media proxy.

**Python AI Runtime (FastAPI + AI Cognition Runtime)** — studied from `reference-frinod-jarvis/`. Key lessons: `OpenAICompatibleProvider` pattern (one class covers OpenAI/Groq/DeepSeek/OpenRouter/NVIDIA NIM), `LLMGateway` with priority-based fallback, `Brain` with Goal lifecycle, `BaseAgent` 7-method contract, `HybridRetriever` with RRF, `RetryPolicy` framework, `ChainOfThought` pure-logic reasoning, `TestDomainAgnosticism` test pattern, typed exception hierarchy, infrastructure kernel freeze pattern.

See `docs/reference-research/` for the complete analysis of every file read.

---

## Status

**Current**: Architecture specification complete. Awaiting review before implementation begins.

**Next**: Review the architecture documents. When approved, Phase 1 implementation begins with `jarvis/kernel/` and `jarvis/transport/`.
