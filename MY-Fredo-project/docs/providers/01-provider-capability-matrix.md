# Provider Capability Matrix

## Important Disclaimer

Free tiers, quotas, and pricing change frequently. This matrix reflects research at the time of writing. Always verify current terms at the provider's official documentation before building on any free tier. Never assume advertised free access is permanent.

---

## Matrix

| Provider | Model | Capability | Free/Quota Status | API Requirements | Latency | Context Window | Modalities | Tool/Function Support | Rate Limits (free) | Fallback Suitability | Self-Hosting |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **NVIDIA NIM** | meta/llama-3.1-8b-instruct | Reasoning, Fast | Free tier (1000 req/day) | API key (free signup) | Low | 128K | Text | Yes (OpenAI-compatible) | 1000 req/day, 40 RPM | Good (fast, free) | Yes (NIM containers) |
| **NVIDIA NIM** | meta/llama-3.3-70b-instruct | Reasoning | Free tier (1000 req/day) | API key (free signup) | Medium | 128K | Text | Yes | 1000 req/day, 40 RPM | Good | Yes |
| **NVIDIA NIM** | microsoft/phi-3-mini-128k-instruct | Fast, Cheap | Free tier | API key (free signup) | Very Low | 128K | Text | Yes | 1000 req/day | Excellent (fast fallback) | Yes |
| **NVIDIA NIM** | nvidia/llama-3.2-nv-embedqa-1b-v2 | Embeddings | Free tier | API key (free signup) | Low | — | Text→Vector | No | 1000 req/day | Good for memory | Yes |
| **OpenAI** | gpt-4o-mini | Reasoning, Vision, Fast | Paid only | API key + billing | Low | 128K | Text, Image | Yes (full) | Paid | Excellent | No |
| **OpenAI** | gpt-4o | Reasoning, Vision, Code | Paid only | API key + billing | Medium | 128K | Text, Image, Audio | Yes (full) | Paid | Good | No |
| **OpenAI** | text-embedding-3-small | Embeddings | Paid only | API key + billing | Low | 8K | Text→Vector | No | Paid | Good for memory | No |
| **Anthropic** | claude-haiku-3.5 | Reasoning, Fast | Paid only | API key + billing | Low | 200K | Text, Image | Yes (full) | Paid | Excellent | No |
| **Anthropic** | claude-sonnet-4.5 | Reasoning, Vision, Code | Paid only | API key + billing | Medium | 200K | Text, Image | Yes (full) | Paid | Good | No |
| **Google** | gemini-2.0-flash | Reasoning, Vision, Fast | Free tier (15 RPM) | API key (free) | Low | 1M | Text, Image, Audio, Video | Yes | 15 RPM, 1M TPD | Good | No |
| **Google** | gemini-2.5-flash | Reasoning, Vision | Free tier (10 RPM) | API key (free) | Medium | 1M | Text, Image, Audio, Video | Yes | 10 RPM | Moderate | No |
| **Google** | text-embedding-004 | Embeddings | Free tier | API key (free) | Low | 2K | Text→Vector | No | 1500 RPD | Good for memory | No |
| **OpenRouter** | (aggregator) | All | Free models available | API key (free signup) | Varies | Varies | Varies | Varies | Varies per model | Good (many free models) | No |
| **OpenRouter** | google/gemma-3-27b-it:free | Reasoning | Free | API key | Medium | 8K | Text | Yes | 20 RPM | Moderate | No |
| **OpenRouter** | meta-llama/llama-3.3-70b-instruct:free | Reasoning | Free | API key | Medium | 128K | Text | Yes | 20 RPM | Good | No |
| **Ollama (local)** | llama3.2:3b | Reasoning, Fast | Free (local) | None (local) | Very Low | 128K | Text | Yes | Unlimited | Excellent (no network) | Yes (is self-hosted) |
| **Ollama (local)** | llama3.2:latest | Reasoning | Free (local) | None (local) | Low | 128K | Text | Yes | Unlimited | Excellent | Yes |
| **Ollama (local)** | nomic-embed-text | Embeddings | Free (local) | None (local) | Very Low | 8K | Text→Vector | No | Unlimited | Excellent for memory | Yes |
| **Ollama (local)** | llava:7b | Vision | Free (local) | None (local) | Medium | 4K | Text, Image | Yes | Unlimited | Good | Yes |
| **ElevenLabs** | scribe_v1 | Speech-to-Text | Free tier (10K chars/month) | API key (free signup) | Low | — | Audio→Text | No | 10K chars/month | Good | No |
| **ElevenLabs** | eleven_flash_v2_5 | Text-to-Speech | Free tier (10K chars/month) | API key (free signup) | Low | — | Text→Audio | No | 10K chars/month | Good | No |
| **Picovoice** | Porcupine | Wake Word | Free tier (non-commercial) | Access key (free signup) | Near-zero (WASM) | — | Audio→Event | No | Unlimited (local) | Excellent | Yes (WASM) |
| **Whisper (local)** | whisper-base | Speech-to-Text | Free (local) | None (local) | Medium | — | Audio→Text | No | Unlimited | Good | Yes |
| **Kokoro (local)** | kokoro-v1 | Text-to-Speech | Free (local, ONNX) | None (local) | Medium-High | — | Text→Audio | No | Unlimited | Moderate (slow) | Yes (ONNX) |

---

## Provider Selection Strategy

### For Development / Zero-Cost Bootstrap

Priority order for zero-cost operation:

1. **NVIDIA NIM** — 1000 free requests/day, OpenAI-compatible API, good models
2. **Google Gemini Flash** — 15 RPM free, 1M context, vision support
3. **OpenRouter free models** — aggregator with rotating free models
4. **Ollama local** — unlimited, no network, best for privacy

### For Production

Priority order for production quality:

1. **Anthropic Claude Haiku** — best latency/quality ratio for voice
2. **OpenAI GPT-4o-mini** — excellent tool calling, reliable
3. **Google Gemini Flash** — best context window, multimodal
4. **NVIDIA NIM** — fallback, cost-effective

### For Embeddings / Memory

1. **Ollama nomic-embed-text** — free, local, good quality
2. **NVIDIA NIM llama-3.2-nv-embedqa** — free tier, good quality
3. **Google text-embedding-004** — free tier, high quality
4. **OpenAI text-embedding-3-small** — best quality, paid

### For Voice (STT)

1. **ElevenLabs Scribe** — best quality, free tier available
2. **Whisper local** — free, private, good quality
3. **Browser SpeechRecognition** — zero setup, unreliable

### For Voice (TTS)

1. **ElevenLabs Flash** — best quality + latency, free tier
2. **Browser speechSynthesis** — zero setup, acceptable quality
3. **Kokoro local** — good quality, slow (not suitable for conversation)

---

## API Key Management

All API keys must be managed through the secrets layer. Never in source code. Never in logs.

**Development**: `.env` file (gitignored), loaded by the kernel config service.

**Production**: OS keychain (Windows Credential Manager, macOS Keychain) or environment variables set by the deployment system.

**Required environment variables:**
```
# AI Providers (all optional — system degrades gracefully)
JARVIS_NVIDIA_API_KEY=
JARVIS_OPENAI_API_KEY=
JARVIS_ANTHROPIC_API_KEY=
JARVIS_GOOGLE_API_KEY=
JARVIS_OPENROUTER_API_KEY=

# Voice
JARVIS_ELEVENLABS_API_KEY=
JARVIS_ELEVENLABS_VOICE_ID=
JARVIS_PICOVOICE_ACCESS_KEY=

# Local models
JARVIS_OLLAMA_BASE_URL=http://localhost:11434

# Memory
JARVIS_DB_PATH=./data/jarvis.db
```

---

## NVIDIA NIM — Detailed Notes

NVIDIA NIM (NVIDIA Inference Microservices) offers a free API tier for developers. As of research time:

- Free tier: 1000 API credits/day
- OpenAI-compatible API endpoint: `https://integrate.api.nvidia.com/v1`
- Models available: Llama 3.1/3.3, Phi-3, Mistral, Gemma, and more
- Embedding models available
- Self-hosting: NIM containers available for on-premises deployment

**Important**: NVIDIA's free tier is a developer preview. Terms may change. The provider mesh must handle quota exhaustion gracefully and fall back to the next provider.

**Integration approach**: Use the OpenAI-compatible endpoint. The OpenAI provider implementation in the provider mesh can be reused with a different base URL and API key.

---

## Fallback Chain Design

The provider mesh implements a fallback chain per capability:

```
REASONING (fast):
  1. NVIDIA NIM llama-3.1-8b (free, fast)
  2. Google Gemini Flash (free tier)
  3. OpenRouter free model
  4. Ollama local (if available)
  5. FAIL with graceful error

REASONING (quality):
  1. Anthropic Claude Haiku (paid)
  2. OpenAI GPT-4o-mini (paid)
  3. Google Gemini Flash (free tier)
  4. NVIDIA NIM llama-3.3-70b (free)
  5. Ollama local

VISION:
  1. Google Gemini Flash (free tier, multimodal)
  2. OpenAI GPT-4o (paid)
  3. Ollama llava (local)
  4. FAIL

EMBEDDINGS:
  1. Ollama nomic-embed-text (local, free)
  2. NVIDIA NIM embedding (free tier)
  3. Google text-embedding-004 (free tier)
  4. OpenAI text-embedding-3-small (paid)
```
