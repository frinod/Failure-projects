# Target Directory Structure

## Overview

The new JARVIS project is a Python monorepo with a TypeScript frontend. The backend is Python (FastAPI + asyncio). The frontend is TypeScript/React. They communicate over WebSocket and HTTP.

This structure is designed for:
- Clear separation between layers
- Easy replacement of any component
- Testability at every level
- Gradual capability addition

---

## Full Directory Tree

```
MY-Fredo-project/
│
├── docs/                              # All documentation (this directory)
│   ├── architecture/                  # Architecture specs and diagrams
│   ├── reference-research/            # Reference repo analysis
│   ├── security/                      # Security architecture
│   ├── providers/                     # Provider capability matrix
│   ├── tools/                         # Tool specifications
│   ├── memory/                        # Memory system design
│   ├── agents/                        # Agent system design
│   ├── perception/                    # Perception layer design
│   ├── ui/                            # Interface layer design
│   └── adr/                           # Architectural Decision Records
│
├── jarvis/                            # Python backend (the brain + kernel)
│   │
│   ├── kernel/                        # Layer 1: JARVIS Kernel
│   │   ├── __init__.py
│   │   ├── lifecycle.py               # Boot, shutdown, health
│   │   ├── config.py                  # Config service, hot reload
│   │   ├── event_bus.py               # Typed publish/subscribe
│   │   ├── state.py                   # Phase machine, global state
│   │   ├── logging.py                 # Structured logging with trace IDs
│   │   ├── telemetry.py               # Metrics, traces, OpenTelemetry
│   │   └── secrets.py                 # Secrets management
│   │
│   ├── providers/                     # Layer 2: AI Provider Mesh
│   │   ├── __init__.py
│   │   ├── base.py                    # IProvider interface
│   │   ├── registry.py                # Provider + model + capability registry
│   │   ├── router.py                  # Capability-based routing
│   │   ├── health.py                  # Health checks, circuit breakers
│   │   ├── cost.py                    # Cost tracking, budget management
│   │   ├── implementations/
│   │   │   ├── __init__.py
│   │   │   ├── nvidia_nim.py          # NVIDIA NIM (OpenAI-compatible)
│   │   │   ├── openai.py              # OpenAI
│   │   │   ├── anthropic.py           # Anthropic
│   │   │   ├── google.py              # Google Gemini
│   │   │   ├── openrouter.py          # OpenRouter aggregator
│   │   │   └── ollama.py              # Local Ollama
│   │   └── tests/
│   │       ├── test_router.py
│   │       ├── test_health.py
│   │       └── test_cost.py
│   │
│   ├── brain/                         # Layer 3: Brain
│   │   ├── __init__.py
│   │   ├── brain.py                   # Main brain orchestrator
│   │   ├── intent.py                  # Intent recognition
│   │   ├── context.py                 # Conversation context management
│   │   ├── persona.py                 # Persona / system prompt management
│   │   └── tests/
│   │       ├── test_intent.py
│   │       └── test_context.py
│   │
│   ├── planner/                       # Layer 4: Planner
│   │   ├── __init__.py
│   │   ├── planner.py                 # Plan generation
│   │   ├── plan.py                    # Plan data structures
│   │   ├── risk.py                    # Risk assessment
│   │   └── tests/
│   │       └── test_planner.py
│   │
│   ├── execution/                     # Layer 5: Execution Engine
│   │   ├── __init__.py
│   │   ├── engine.py                  # Plan execution
│   │   ├── retry.py                   # Retry policies
│   │   ├── verification.py            # Result verification
│   │   ├── rollback.py                # Rollback where possible
│   │   └── tests/
│   │       ├── test_engine.py
│   │       └── test_retry.py
│   │
│   ├── tools/                         # Layer 6: Tool OS
│   │   ├── __init__.py
│   │   ├── registry.py                # Tool registry
│   │   ├── base.py                    # ITool interface + metadata schema
│   │   ├── implementations/
│   │   │   ├── __init__.py
│   │   │   ├── filesystem.py          # File read/write/search
│   │   │   ├── terminal.py            # Shell command execution
│   │   │   ├── browser.py             # Browser automation
│   │   │   ├── http_client.py         # HTTP API calls
│   │   │   ├── git.py                 # Git operations
│   │   │   ├── documents.py           # Document read/write
│   │   │   └── search.py              # Web search
│   │   └── tests/
│   │       ├── test_filesystem.py
│   │       ├── test_terminal.py
│   │       └── test_registry.py
│   │
│   ├── perception/                    # Layer 7: Perception
│   │   ├── __init__.py
│   │   ├── pipeline.py                # Perception pipeline orchestrator
│   │   ├── vad.py                     # Voice activity detection
│   │   ├── wake_word.py               # Wake word detection
│   │   ├── assembler.py               # Utterance assembly
│   │   ├── echo_filter.py             # Echo cancellation
│   │   ├── stt/
│   │   │   ├── __init__.py
│   │   │   ├── base.py                # ISTT interface
│   │   │   ├── elevenlabs.py          # ElevenLabs Scribe
│   │   │   ├── whisper_local.py       # Local Whisper
│   │   │   └── browser_fallback.py    # Browser SpeechRecognition (via WS)
│   │   ├── tts/
│   │   │   ├── __init__.py
│   │   │   ├── base.py                # ITTS interface
│   │   │   ├── elevenlabs.py          # ElevenLabs TTS
│   │   │   └── browser_fallback.py    # Browser speechSynthesis (via WS)
│   │   ├── vision/
│   │   │   ├── __init__.py
│   │   │   ├── camera.py              # Camera capture (via browser WS)
│   │   │   ├── screenshot.py          # Screen capture
│   │   │   └── ocr.py                 # OCR
│   │   └── tests/
│   │       ├── test_assembler.py
│   │       ├── test_echo_filter.py
│   │       └── test_vad.py
│   │
│   ├── memory/                        # Layer 8: Memory
│   │   ├── __init__.py
│   │   ├── memory.py                  # Memory facade
│   │   ├── working.py                 # Working memory (in-process)
│   │   ├── episodic.py                # Episodic memory (SQLite)
│   │   ├── semantic.py                # Semantic memory (vector store)
│   │   ├── preferences.py             # User preferences
│   │   ├── consolidation.py           # Memory consolidation
│   │   ├── retrieval.py               # Retrieval + ranking
│   │   └── tests/
│   │       ├── test_working.py
│   │       ├── test_episodic.py
│   │       └── test_semantic.py
│   │
│   ├── agents/                        # Layer 9: Agent System
│   │   ├── __init__.py
│   │   ├── system.py                  # Agent system orchestrator
│   │   ├── base.py                    # IAgent interface
│   │   ├── supervisor.py              # Agent supervision
│   │   ├── implementations/
│   │   │   ├── __init__.py
│   │   │   ├── research.py            # Research agent
│   │   │   ├── code.py                # Code agent
│   │   │   └── writing.py             # Writing agent
│   │   └── tests/
│   │       └── test_system.py
│   │
│   ├── devices/                       # Layer 10: Device Control
│   │   ├── __init__.py
│   │   ├── base.py                    # IDeviceProvider interface
│   │   ├── implementations/
│   │   │   ├── __init__.py
│   │   │   ├── home_assistant.py      # Home Assistant
│   │   │   └── notifications.py       # Desktop notifications
│   │   └── tests/
│   │       └── test_devices.py
│   │
│   ├── security/                      # Layer 12: Security (cross-cutting)
│   │   ├── __init__.py
│   │   ├── policy.py                  # Permission policy engine
│   │   ├── audit.py                   # Audit log
│   │   ├── confirmation.py            # Confirmation flow
│   │   ├── ssrf_guard.py              # SSRF protection
│   │   ├── secrets.py                 # Secrets access
│   │   └── tests/
│   │       ├── test_policy.py
│   │       ├── test_audit.py
│   │       └── test_ssrf_guard.py
│   │
│   ├── transport/                     # WebSocket + HTTP server
│   │   ├── __init__.py
│   │   ├── server.py                  # FastAPI app, WebSocket handler
│   │   ├── protocol.py                # Message types, serialisation
│   │   ├── cors.py                    # CORS + origin validation
│   │   ├── media_proxy.py             # Image/media proxy (SSRF-guarded)
│   │   └── tests/
│   │       └── test_server.py
│   │
│   └── tests/                         # Integration tests
│       ├── integration/
│       │   ├── test_conversation.py
│       │   ├── test_tool_execution.py
│       │   └── test_provider_fallback.py
│       └── conftest.py
│
├── interface/                         # TypeScript frontend (the face)
│   ├── src/
│   │   ├── kernel/
│   │   │   ├── store.ts               # Zustand state store
│   │   │   ├── events.ts              # Event types
│   │   │   └── config.ts              # Frontend config
│   │   ├── transport/
│   │   │   ├── bridge.ts              # WebSocket client
│   │   │   └── protocol.ts            # Message types
│   │   ├── perception/
│   │   │   ├── voice.ts               # Voice loop (VAD + wake word)
│   │   │   ├── vad.ts                 # Voice activity detection
│   │   │   ├── wake_word.ts           # Wake word (Porcupine / browser)
│   │   │   ├── assembler.ts           # Utterance assembly
│   │   │   ├── echo_filter.ts         # Echo cancellation
│   │   │   ├── audio.ts               # Mic capture, analyser
│   │   │   ├── tts.ts                 # TTS (ElevenLabs / browser)
│   │   │   └── camera.ts              # Camera capture
│   │   ├── interface/
│   │   │   ├── hud/
│   │   │   │   ├── Hud.tsx            # HUD root
│   │   │   │   ├── Panels.tsx         # Panel cards
│   │   │   │   ├── Blades.tsx         # Blade surface
│   │   │   │   └── design_system.ts   # .hud-* class definitions
│   │   │   ├── scene/
│   │   │   │   ├── Scene.tsx          # Three.js scene
│   │   │   │   ├── Reactor.tsx        # Arc reactor
│   │   │   │   └── Particles.tsx      # Particle field
│   │   │   ├── Boot.tsx               # Boot sequence
│   │   │   ├── Diagnostics.tsx        # Debug panel
│   │   │   └── StatusBar.tsx          # Phase + tool indicator
│   │   ├── App.tsx                    # Root component, conversation loop
│   │   ├── main.tsx                   # Entry point
│   │   └── index.css
│   ├── public/
│   │   └── audio/                     # Boot sounds, ambient
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   └── index.html
│
├── data/                              # Runtime data (gitignored)
│   ├── jarvis.db                      # SQLite database
│   ├── logs/                          # Structured log files
│   └── audit/                         # Audit log files
│
├── tests/                             # Top-level test utilities
│   ├── fixtures/                      # Shared test fixtures
│   └── helpers/                       # Test helpers
│
├── scripts/                           # Developer scripts
│   ├── start.py                       # Start everything
│   ├── setup.py                       # First-time setup check
│   └── migrate.py                     # Database migrations
│
├── .env.example                       # Example environment variables
├── .gitignore
├── pyproject.toml                     # Python project config (uv/pip)
├── requirements.txt                   # Python dependencies
├── requirements-dev.txt               # Dev dependencies
└── README.md
```

---

## Key Design Decisions in the Structure

### Python backend, TypeScript frontend

The backend is Python because:
- Richer ecosystem for AI/ML (embeddings, local models, data processing)
- Better async support for long-running operations
- Easier to integrate with local tools (subprocess, filesystem)
- More portable than Node.js for server-side AI work

The frontend is TypeScript/React because:
- Browser APIs (WebAudio, SpeechRecognition, WebGL, Camera) are JavaScript-native
- Three.js ecosystem is JavaScript-first
- The frinod reference proves this stack works well for the HUD

### One transport layer

The `transport/` module in the backend is the only place that knows about WebSocket and HTTP. All other layers communicate through the event bus and interfaces. This means the transport can be replaced (e.g., with gRPC or a different protocol) without touching business logic.

### Tests co-located with implementation

Each module has a `tests/` subdirectory. Tests are written alongside the code they test, not in a separate top-level directory. This makes it harder to forget to write tests and easier to find the tests for a given module.

### Data directory is gitignored

The `data/` directory contains runtime state (database, logs, audit). It is never committed. The schema is managed by migrations in `scripts/migrate.py`.

### No `src/` wrapper

The Python package is `jarvis/` directly. No extra `src/` nesting. The frontend uses `interface/src/` because Vite expects it.
