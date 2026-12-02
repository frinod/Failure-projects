from __future__ import annotations

import time
from typing import AsyncGenerator

from jarvis.providers.base import (
    AuthenticationError,
    IProvider,
    InvalidRequestError,
    ProviderRequest,
    ProviderResponse,
    ProviderTimeoutError,
    RateLimitError,
    TokenUsage,
)


class GeminiProvider(IProvider):
    """
    Google Gemini via google-generativeai SDK.
    Handles strict user/model alternation — system prompt injected as first user turn.
    """

    def __init__(self, api_key: str, model: str, capabilities: list[str]) -> None:
        self._api_key = api_key
        self._model = model
        self._capabilities = capabilities

    @property
    def name(self) -> str:
        return "gemini"

    @property
    def capabilities(self) -> list[str]:
        return self._capabilities

    def _build_contents(self, request: ProviderRequest) -> tuple[str | None, list[dict]]:
        """
        Splits messages into system_instruction + alternating user/model turns.
        Gemini requires strict alternation and does not accept 'system' role in contents.
        """
        system_text: str | None = None
        contents: list[dict] = []

        for msg in request.messages:
            if msg.role == "system":
                system_text = msg.content
            elif msg.role == "user":
                contents.append({"role": "user", "parts": [{"text": msg.content}]})
            elif msg.role == "assistant":
                contents.append({"role": "model", "parts": [{"text": msg.content}]})

        # Gemini requires the conversation to start with a user turn
        if not contents or contents[0]["role"] != "user":
            contents.insert(0, {"role": "user", "parts": [{"text": "Hello"}]})

        return system_text, contents

    async def complete(self, request: ProviderRequest) -> ProviderResponse:
        try:
            import google.generativeai as genai
        except ImportError as e:
            raise ProviderTimeoutError("google-generativeai not installed") from e

        genai.configure(api_key=self._api_key)
        system_text, contents = self._build_contents(request)

        model_kwargs: dict = {
            "generation_config": {
                "temperature": request.temperature,
                "max_output_tokens": request.max_tokens,
            }
        }
        if system_text:
            model_kwargs["system_instruction"] = system_text

        start = time.monotonic()
        try:
            model = genai.GenerativeModel(self._model, **model_kwargs)
            response = model.generate_content(contents)
        except Exception as e:
            msg = str(e).lower()
            if "api key" in msg or "authentication" in msg:
                raise AuthenticationError(f"gemini: {e}") from e
            if "quota" in msg or "rate" in msg:
                raise RateLimitError(f"gemini: {e}") from e
            if "invalid" in msg:
                raise InvalidRequestError(f"gemini: {e}") from e
            raise ProviderTimeoutError(f"gemini: {e}") from e

        latency_ms = (time.monotonic() - start) * 1000
        usage = response.usage_metadata
        return ProviderResponse(
            content=response.text,
            provider_name="gemini",
            model=self._model,
            usage=TokenUsage(
                prompt_tokens=getattr(usage, "prompt_token_count", 0),
                completion_tokens=getattr(usage, "candidates_token_count", 0),
                total_tokens=getattr(usage, "total_token_count", 0),
            ),
            latency_ms=latency_ms,
        )

    async def stream(self, request: ProviderRequest) -> AsyncGenerator[str, None]:
        try:
            import google.generativeai as genai
        except ImportError as e:
            raise ProviderTimeoutError("google-generativeai not installed") from e

        genai.configure(api_key=self._api_key)
        system_text, contents = self._build_contents(request)

        model_kwargs: dict = {
            "generation_config": {
                "temperature": request.temperature,
                "max_output_tokens": request.max_tokens,
            }
        }
        if system_text:
            model_kwargs["system_instruction"] = system_text

        try:
            model = genai.GenerativeModel(self._model, **model_kwargs)
            for chunk in model.generate_content(contents, stream=True):
                if chunk.text:
                    yield chunk.text
        except Exception as e:
            raise ProviderTimeoutError(f"gemini stream: {e}") from e

    async def health(self) -> bool:
        try:
            import google.generativeai as genai
            genai.configure(api_key=self._api_key)
            list(genai.list_models())
            return True
        except Exception:
            return False
