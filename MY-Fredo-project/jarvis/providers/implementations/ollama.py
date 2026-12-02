from __future__ import annotations

import time
from typing import AsyncGenerator

import httpx

from jarvis.providers.base import (
    IProvider,
    ProviderRequest,
    ProviderResponse,
    ProviderTimeoutError,
    TokenUsage,
)


class OllamaProvider(IProvider):
    """Local Ollama — no API key, unlimited, private."""

    def __init__(self, base_url: str, model: str, capabilities: list[str]) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._capabilities = capabilities

    @property
    def name(self) -> str:
        return "ollama"

    @property
    def capabilities(self) -> list[str]:
        return self._capabilities

    def _build_body(self, request: ProviderRequest, stream: bool) -> dict:
        return {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "stream": stream,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
            },
        }

    async def complete(self, request: ProviderRequest) -> ProviderResponse:
        start = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=request.timeout_s) as client:
                resp = await client.post(
                    f"{self._base_url}/api/chat",
                    json=self._build_body(request, stream=False),
                )
        except httpx.TimeoutException as e:
            raise ProviderTimeoutError("ollama: request timed out") from e
        except httpx.ConnectError as e:
            raise ProviderTimeoutError("ollama: cannot connect — is Ollama running?") from e

        if resp.status_code >= 400:
            raise ProviderTimeoutError(f"ollama: error {resp.status_code}")

        data = resp.json()
        latency_ms = (time.monotonic() - start) * 1000
        return ProviderResponse(
            content=data["message"]["content"],
            provider_name="ollama",
            model=self._model,
            usage=TokenUsage(
                prompt_tokens=data.get("prompt_eval_count", 0),
                completion_tokens=data.get("eval_count", 0),
                total_tokens=data.get("prompt_eval_count", 0) + data.get("eval_count", 0),
            ),
            latency_ms=latency_ms,
        )

    async def stream(self, request: ProviderRequest) -> AsyncGenerator[str, None]:
        import json
        try:
            async with httpx.AsyncClient(timeout=request.timeout_s) as client:
                async with client.stream(
                    "POST",
                    f"{self._base_url}/api/chat",
                    json=self._build_body(request, stream=True),
                ) as resp:
                    async for line in resp.aiter_lines():
                        if not line:
                            continue
                        data = json.loads(line)
                        if content := data.get("message", {}).get("content"):
                            yield content
                        if data.get("done"):
                            return
        except httpx.ConnectError as e:
            raise ProviderTimeoutError("ollama: cannot connect — is Ollama running?") from e

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{self._base_url}/api/tags")
            return resp.status_code == 200
        except Exception:
            return False
