from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass, field
from typing import AsyncGenerator, Optional

from jarvis.kernel.logging import get_logger
from jarvis.providers.base import (
    AuthenticationError,
    IProvider,
    InvalidRequestError,
    ProviderError,
    ProviderRequest,
    ProviderResponse,
    ProviderTimeoutError,
    RateLimitError,
)

logger = get_logger("providers.gateway")

# Errors that are safe to retry
_RETRYABLE = (ProviderTimeoutError, RateLimitError)
# Errors that must NOT be retried
_NO_RETRY = (AuthenticationError, InvalidRequestError)


@dataclass
class _Entry:
    name: str
    provider: IProvider
    priority: int
    healthy: bool = True
    last_check: float = 0.0
    total_tokens: int = 0
    total_calls: int = 0


class ProviderGateway:
    """
    Priority registry with retry (exponential jitter), fallback chain,
    capability routing, and periodic health checks.
    """

    _HEALTH_INTERVAL = 60.0  # seconds between health checks
    _MAX_RETRIES = 3
    _BASE_DELAY = 2.0
    _MAX_DELAY = 20.0
    _JITTER = 0.2

    def __init__(self) -> None:
        self._entries: list[_Entry] = []
        self._default: Optional[str] = None
        self._health_task: Optional[asyncio.Task] = None

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register(
        self,
        provider: IProvider,
        priority: int,
        default: bool = False,
    ) -> None:
        entry = _Entry(name=provider.name, provider=provider, priority=priority)
        self._entries.append(entry)
        self._entries.sort(key=lambda e: e.priority)
        if default or self._default is None:
            self._default = provider.name
        logger.info("provider_registered", name=provider.name, priority=priority)

    def has_any_provider(self) -> bool:
        return len(self._entries) > 0

    # ------------------------------------------------------------------
    # Routing
    # ------------------------------------------------------------------

    def _select(
        self,
        required_capabilities: list[str],
        exclude: set[str],
        preferred: Optional[str],
    ) -> Optional[_Entry]:
        candidates = [
            e for e in self._entries
            if e.name not in exclude
            and e.healthy
            and all(c in e.provider.capabilities for c in required_capabilities)
        ]
        if not candidates:
            return None
        if preferred:
            for c in candidates:
                if c.name == preferred:
                    return c
        return candidates[0]  # already sorted by priority

    # ------------------------------------------------------------------
    # Completion
    # ------------------------------------------------------------------

    async def complete(
        self,
        request: ProviderRequest,
        cancel_event: Optional[asyncio.Event] = None,
    ) -> ProviderResponse:
        failed: set[str] = set()
        last_error: Optional[Exception] = None

        while True:
            entry = self._select(
                request.required_capabilities,
                failed,
                request.preferred_provider,
            )
            if entry is None:
                if last_error:
                    raise last_error
                raise ProviderError("No provider available")

            for attempt in range(self._MAX_RETRIES):
                if cancel_event and cancel_event.is_set():
                    raise asyncio.CancelledError()
                try:
                    response = await entry.provider.complete(request)
                    entry.total_tokens += response.usage.total_tokens
                    entry.total_calls += 1
                    response.retry_count = attempt
                    logger.info(
                        "provider_complete",
                        provider=entry.name,
                        tokens=response.usage.total_tokens,
                        latency_ms=round(response.latency_ms),
                    )
                    return response
                except _NO_RETRY as e:
                    logger.warning("provider_no_retry", provider=entry.name, error=str(e))
                    failed.add(entry.name)
                    last_error = e
                    break
                except _RETRYABLE as e:
                    last_error = e
                    if attempt < self._MAX_RETRIES - 1:
                        delay = min(
                            self._BASE_DELAY * (1.5 ** attempt),
                            self._MAX_DELAY,
                        )
                        delay *= 1 + random.uniform(-self._JITTER, self._JITTER)
                        logger.warning(
                            "provider_retry",
                            provider=entry.name,
                            attempt=attempt + 1,
                            delay_s=round(delay, 2),
                            error=str(e),
                        )
                        await asyncio.sleep(delay)
                    else:
                        failed.add(entry.name)
                        break
                except Exception as e:
                    logger.error("provider_unexpected_error", provider=entry.name, error=str(e))
                    failed.add(entry.name)
                    last_error = e
                    break

    # ------------------------------------------------------------------
    # Streaming
    # ------------------------------------------------------------------

    async def stream(
        self,
        request: ProviderRequest,
        cancel_event: Optional[asyncio.Event] = None,
    ) -> AsyncGenerator[str, None]:
        failed: set[str] = set()

        while True:
            entry = self._select(
                request.required_capabilities,
                failed,
                request.preferred_provider,
            )
            if entry is None:
                raise ProviderError("No provider available for streaming")

            # Retry with backoff on rate-limit, same as complete()
            for attempt in range(self._MAX_RETRIES):
                if cancel_event and cancel_event.is_set():
                    return
                try:
                    async for chunk in entry.provider.stream(request):
                        if cancel_event and cancel_event.is_set():
                            return
                        yield chunk
                    entry.total_calls += 1
                    return
                except _NO_RETRY as e:
                    logger.warning("stream_no_retry", provider=entry.name, error=str(e))
                    raise
                except _RETRYABLE as e:
                    if attempt < self._MAX_RETRIES - 1:
                        delay = min(
                            self._BASE_DELAY * (1.5 ** attempt),
                            self._MAX_DELAY,
                        )
                        delay *= 1 + random.uniform(-self._JITTER, self._JITTER)
                        logger.warning(
                            "stream_retry",
                            provider=entry.name,
                            attempt=attempt + 1,
                            delay_s=round(delay, 2),
                            error=str(e),
                        )
                        await asyncio.sleep(delay)
                    else:
                        logger.warning("stream_fallback", provider=entry.name, error=str(e))
                        failed.add(entry.name)
                        break
                except Exception as e:
                    logger.warning("stream_fallback", provider=entry.name, error=str(e))
                    failed.add(entry.name)
                    break

    # ------------------------------------------------------------------
    # Health checks
    # ------------------------------------------------------------------

    async def run_health_checks(self) -> None:
        now = time.monotonic()
        for entry in self._entries:
            if now - entry.last_check < self._HEALTH_INTERVAL:
                continue
            try:
                entry.healthy = await entry.provider.health()
                entry.last_check = now
                logger.debug("health_check", provider=entry.name, healthy=entry.healthy)
            except Exception as e:
                entry.healthy = False
                logger.warning("health_check_error", provider=entry.name, error=str(e))

    def start_health_loop(self) -> None:
        async def _loop() -> None:
            while True:
                await self.run_health_checks()
                await asyncio.sleep(self._HEALTH_INTERVAL)

        self._health_task = asyncio.create_task(_loop())

    def stop_health_loop(self) -> None:
        if self._health_task:
            self._health_task.cancel()

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------

    def stats(self) -> list[dict]:
        return [
            {
                "name": e.name,
                "priority": e.priority,
                "healthy": e.healthy,
                "total_calls": e.total_calls,
                "total_tokens": e.total_tokens,
                "capabilities": e.provider.capabilities,
            }
            for e in self._entries
        ]
