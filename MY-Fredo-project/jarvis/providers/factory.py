from __future__ import annotations

from jarvis.kernel.config import Config
from jarvis.kernel.logging import get_logger
from jarvis.providers.gateway import ProviderGateway
from jarvis.providers.implementations import (
    GeminiProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
)

logger = get_logger("providers.factory")


async def build_gateway(config: Config) -> ProviderGateway:
    """
    Register all providers found in config, in priority order.
    Priority: NVIDIA NIM → Groq → Gemini → OpenRouter → Anthropic → OpenAI → Ollama
    """
    gateway = ProviderGateway()

    if config.nvidia_api_key:
        gateway.register(
            OpenAICompatibleProvider(
                api_key=config.nvidia_api_key,
                model="meta/llama-3.1-8b-instruct",
                base_url="https://integrate.api.nvidia.com/v1",
                provider_name="nvidia_nim",
                capabilities=["reasoning", "fast", "free_tier"],
            ),
            priority=10,
            default=True,
        )

    if config.groq_api_key:
        gateway.register(
            OpenAICompatibleProvider(
                api_key=config.groq_api_key,
                model="qwen/qwen3.8-27b",
                base_url="https://api.groq.com/openai/v1",
                provider_name="groq",
                capabilities=["reasoning", "fast", "free_tier"],
            ),
            priority=20,
        )

    if config.google_api_key:
        gateway.register(
            GeminiProvider(
                api_key=config.google_api_key,
                model="gemini-2.0-flash",
                capabilities=["reasoning", "vision", "free_tier"],
            ),
            priority=30,
        )

    if config.openrouter_api_key:
        gateway.register(
            OpenAICompatibleProvider(
                api_key=config.openrouter_api_key,
                model="meta-llama/llama-3.3-70b-instruct:free",
                base_url="https://openrouter.ai/api/v1",
                provider_name="openrouter",
                capabilities=["reasoning", "free_tier"],
            ),
            priority=40,
        )

    if config.anthropic_api_key:
        gateway.register(
            OpenAICompatibleProvider(
                api_key=config.anthropic_api_key,
                model="claude-haiku-3-5-20241022",
                base_url="https://api.anthropic.com/v1",
                provider_name="anthropic",
                capabilities=["reasoning", "vision", "code"],
            ),
            priority=50,
        )

    if config.openai_api_key:
        gateway.register(
            OpenAICompatibleProvider(
                api_key=config.openai_api_key,
                model="gpt-4o-mini",
                base_url="https://api.openai.com/v1",
                provider_name="openai",
                capabilities=["reasoning", "vision", "code"],
            ),
            priority=60,
        )

    # Ollama — check if reachable
    ollama = OllamaProvider(
        base_url=config.ollama_base_url,
        model=config.ollama_model,
        capabilities=["reasoning", "local", "private"],
    )
    if await ollama.health():
        gateway.register(ollama, priority=70)
        logger.info("ollama_available", model=config.ollama_model)
    else:
        logger.info("ollama_not_available", base_url=config.ollama_base_url)

    if not gateway.has_any_provider():
        logger.warning("no_provider_configured", msg="JARVIS will use keyword fallback only")
    else:
        logger.info("gateway_ready", providers=[s["name"] for s in gateway.stats()])

    return gateway
