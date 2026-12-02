from __future__ import annotations

import time
from typing import AsyncGenerator

import httpx

from jarvis.providers.base import (
    AuthenticationError,
    IProvider,
    InvalidRequestError,
    ProviderMessage,
    ProviderRequest,
    ProviderResponse,
    ProviderTimeoutError,
    RateLimitError,
    TokenUsage,
)


class OpenAICompatibleProvider(IProvider):
    """
    Covers: OpenAI, Groq, DeepSeek, OpenRouter, NVIDIA NIM.
    All expose the same /chat/completions endpoint shape.
    """

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str,
        provider_name: str,
        capabilities: list[str],
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._name = provider_name
        self._capabilities = capabilities

    @property
    def name(self) -> str:
        return self._name

    @property
    def capabilities(self) -> list[str]:
        return self._capabilities

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def _build_body(self, request: ProviderRequest, stream: bool) -> dict:
        return {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": stream,
        }

    def _raise_for_status(self, status: int, body: str) -> None:
        if status == 401:
            raise AuthenticationError(f"{self._name}: authentication failed")
        if status == 429:
            raise RateLimitError(f"{self._name}: rate limit exceeded")
        if status in (400, 404):
            raise InvalidRequestError(f"{self._name}: invalid request — {body}")
        if status >= 500:
            raise ProviderTimeoutError(f"{self._name}: server error {status}")

    async def complete(self, request: ProviderRequest) -> ProviderResponse:
        start = time.monotonic()
        async with httpx.AsyncClient(timeout=request.timeout_s) as client:
            try:
                resp = await client.post(
                    f"{self._base_url}/chat/completions",
                    headers=self._headers(),
                    json=self._build_body(request, stream=False),
                )
            except httpx.TimeoutException as e:
                raise ProviderTimeoutError(f"{self._name}: request timed out") from e

        self._raise_for_status(resp.status_code, resp.text)
        data = resp.json()
        latency_ms = (time.monotonic() - start) * 1000

        if "error" in data:
            raise InvalidRequestError(f"{self._name}: {data['error']}")
        if "choices" not in data or not data["choices"]:
            raise ProviderTimeoutError(f"{self._name}: unexpected response shape: {data}")

        choice = data["choices"][0]
        usage_raw = data.get("usage", {})
        return ProviderResponse(
            content=choice["message"]["content"],
            provider_name=self._name,
            model=data.get("model", self._model),
            usage=TokenUsage(
                prompt_tokens=usage_raw.get("prompt_tokens", 0),
                completion_tokens=usage_raw.get("completion_tokens", 0),
                total_tokens=usage_raw.get("total_tokens", 0),
            ),
            latency_ms=latency_ms,
            finish_reason=choice.get("finish_reason", "stop"),
        )

    async def stream(self, request: ProviderRequest) -> AsyncGenerator[str, None]:
        async with httpx.AsyncClient(timeout=request.timeout_s) as client:
            try:
                async with client.stream(
                    "POST",
                    f"{self._base_url}/chat/completions",
                    headers=self._headers(),
                    json=self._build_body(request, stream=True),
                ) as resp:
                    self._raise_for_status(resp.status_code, "")
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        payload = line[6:]
                        if payload.strip() == "[DONE]":
                            return
                        import json
                        data = json.loads(payload)
                        delta = data["choices"][0].get("delta", {})
                        if content := delta.get("content"):
                            yield content
            except httpx.TimeoutException as e:
                raise ProviderTimeoutError(f"{self._name}: stream timed out") from e

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    f"{self._base_url}/models",
                    headers=self._headers(),
                )
            return resp.status_code < 500
        except Exception:
            return False
