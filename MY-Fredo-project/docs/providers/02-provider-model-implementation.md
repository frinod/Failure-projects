# Provider Model — Updated from Real Source Analysis

## Key Finding from frinod/Jarvis Python Source

The most important pattern from the Python AI runtime is the `OpenAICompatibleProvider`:

```python
class OpenAICompatibleProvider(LLMProvider):
    def __init__(self, api_key: str, model: str, base_url: str = "https://api.openai.com/v1"):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
```

One class, configured differently, covers:
- OpenAI: `base_url="https://api.openai.com/v1"`
- Groq: `base_url="https://api.groq.com/openai/v1"`
- DeepSeek: `base_url="https://api.deepseek.com/v1"`
- OpenRouter: `base_url="https://openrouter.ai/api/v1"`
- NVIDIA NIM: `base_url="https://integrate.api.nvidia.com/v1"`

This is the foundation of the provider mesh. No separate SDK per provider.

---

## IProvider Interface

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import AsyncGenerator, List, Optional, Any, Dict

@dataclass
class ProviderMessage:
    role: str   # system | user | assistant
    content: str

@dataclass
class ProviderRequest:
    messages: List[ProviderMessage]
    temperature: float = 0.7
    max_tokens: int = 1024
    stream: bool = False
    preferred_provider: Optional[str] = None
    timeout_s: float = 60.0
    metadata: Dict[str, Any] = field(default_factory=dict)

@dataclass
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

@dataclass
class ProviderResponse:
    content: str
    provider_name: str
    model: str
    usage: TokenUsage
    latency_ms: float
    finish_reason: str = "stop"
    retry_count: int = 0

class IProvider(ABC):
    @abstractmethod
    async def complete(self, request: ProviderRequest) -> ProviderResponse: ...

    @abstractmethod
    async def stream(self, request: ProviderRequest) -> AsyncGenerator[str, None]: ...

    @abstractmethod
    async def health(self) -> bool: ...

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def capabilities(self) -> list[str]: ...
```

---

## OpenAICompatibleProvider (covers 5 providers)

```python
class OpenAICompatibleProvider(IProvider):
    """
    Covers: OpenAI, Groq, DeepSeek, OpenRouter, NVIDIA NIM.
    All use the same /chat/completions endpoint shape.
    """
    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str,
        provider_name: str,
        capabilities: list[str],
    ):
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._name = provider_name
        self._capabilities = capabilities
```

---

## Provider Registry and Gateway

Directly adopted from frinod/Jarvis Python source, with additions:

```python
@dataclass
class ProviderEntry:
    name: str
    provider: IProvider
    priority: int       # lower = higher priority
    cost_per_1k_tokens: float = 0.0
    avg_latency_ms: float = 0.0
    health_status: bool = True
    last_health_check: float = 0.0

class ProviderGateway:
    """
    Priority registry with retry, fallback chain, health checks, cost tracking.
    Adopted from frinod/Jarvis LLMGateway with additions.
    """
    def register(self, name: str, provider: IProvider, priority: int, default: bool = False) -> None: ...
    async def complete(self, request: ProviderRequest, cancel_event=None) -> ProviderResponse: ...
    async def stream(self, request: ProviderRequest, cancel_event=None) -> AsyncGenerator[str, None]: ...
    async def run_health_checks(self) -> None: ...  # called every 60s
    def get_cost_summary(self) -> dict: ...
```

---

## Provider Registration (startup sequence)

```python
# Priority order: free/fast first, paid/quality as fallback
# Adopted from frinod/Jarvis main.py startup pattern

gateway = ProviderGateway(retry_policy=LLM_RETRY)

# Priority 1: NVIDIA NIM (free tier, OpenAI-compatible)
if nvidia_key := config.get("JARVIS_NVIDIA_API_KEY"):
    gateway.register("nvidia_nim",
        OpenAICompatibleProvider(nvidia_key, "meta/llama-3.1-8b-instruct",
            "https://integrate.api.nvidia.com/v1", "nvidia_nim",
            ["reasoning", "fast", "free_tier"]),
        priority=10, default=True)

# Priority 2: Groq (free tier, fast)
if groq_key := config.get("JARVIS_GROQ_API_KEY"):
    gateway.register("groq",
        OpenAICompatibleProvider(groq_key, "llama-3.3-70b-versatile",
            "https://api.groq.com/openai/v1", "groq",
            ["reasoning", "fast", "free_tier"]),
        priority=20)

# Priority 3: Google Gemini (free tier, vision)
if gemini_key := config.get("JARVIS_GOOGLE_API_KEY"):
    gateway.register("gemini",
        GeminiProvider(gemini_key, "gemini-2.0-flash", ["reasoning", "vision", "free_tier"]),
        priority=30)

# Priority 4: OpenRouter (free models available)
if openrouter_key := config.get("JARVIS_OPENROUTER_API_KEY"):
    gateway.register("openrouter",
        OpenAICompatibleProvider(openrouter_key, "meta-llama/llama-3.3-70b-instruct:free",
            "https://openrouter.ai/api/v1", "openrouter",
            ["reasoning", "free_tier"]),
        priority=40)

# Priority 5: Anthropic (paid, high quality)
if anthropic_key := config.get("JARVIS_ANTHROPIC_API_KEY"):
    gateway.register("anthropic",
        AnthropicProvider(anthropic_key, "claude-haiku-3.5", ["reasoning", "vision", "code"]),
        priority=50)

# Priority 6: OpenAI (paid, high quality)
if openai_key := config.get("JARVIS_OPENAI_API_KEY"):
    gateway.register("openai",
        OpenAICompatibleProvider(openai_key, "gpt-4o-mini",
            "https://api.openai.com/v1", "openai",
            ["reasoning", "vision", "code"]),
        priority=60)

# Priority 7: Ollama (local, unlimited, private)
if await ollama_available():
    gateway.register("ollama",
        OllamaProvider("http://localhost:11434", "llama3.2", ["reasoning", "local", "private"]),
        priority=70)

if not gateway.has_any_provider():
    logger.warning("No LLM provider configured. JARVIS will use keyword fallback only.")
```

---

## Capability-Based Routing

For requests that need specific capabilities (e.g., vision), the gateway selects the best available provider with that capability:

```python
# Route to vision-capable provider
request = ProviderRequest(
    messages=[...],
    metadata={"required_capabilities": ["vision"]}
)
# Gateway selects: gemini (priority 30) over nvidia_nim (priority 10, no vision)
response = await gateway.complete(request)
```

---

## Retry Policy (adopted from frinod/Jarvis)

```python
LLM_RETRY = RetryPolicy(
    max_attempts=3,
    strategy=RetryStrategy.EXPONENTIAL_JITTER,
    base_delay_s=2.0,
    max_delay_s=20.0,
    multiplier=1.5,
    jitter_pct=0.2,
    timeout_s=60.0,
    retryable_on=(LLMTimeoutError, ProviderRateLimitError),
    no_retry_on=(AuthenticationError, InvalidRequestError),
    provider="llm",
)
```

---

## Zero-Cost Bootstrap

The system works with zero paid API keys:

1. NVIDIA NIM free tier (1000 req/day) — primary
2. Groq free tier (fast, generous limits) — secondary
3. Google Gemini free tier (15 RPM) — vision fallback
4. OpenRouter free models — additional fallback
5. Ollama local — unlimited, private, no network

If all fail: keyword-based fallback (adopted from frinod/Jarvis `_smart_fallback()`).
