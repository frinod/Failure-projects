from __future__ import annotations

import pytest

from jarvis.providers.base import (
    AuthenticationError,
    IProvider,
    ProviderMessage,
    ProviderRequest,
    ProviderResponse,
    ProviderTimeoutError,
    TokenUsage,
)
from jarvis.providers.gateway import ProviderGateway


def _make_response(provider_name: str, content: str = "ok") -> ProviderResponse:
    return ProviderResponse(
        content=content,
        provider_name=provider_name,
        model="test-model",
        usage=TokenUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        latency_ms=100.0,
    )


class _OkProvider(IProvider):
    def __init__(self, name: str, caps: list[str] | None = None) -> None:
        self._name = name
        self._caps = caps or ["reasoning"]
        self.call_count = 0

    @property
    def name(self) -> str:
        return self._name

    @property
    def capabilities(self) -> list[str]:
        return self._caps

    async def complete(self, request: ProviderRequest) -> ProviderResponse:
        self.call_count += 1
        return _make_response(self._name)

    async def stream(self, request: ProviderRequest):
        yield "hello"

    async def health(self) -> bool:
        return True


class _FailProvider(IProvider):
    def __init__(self, name: str, error: Exception) -> None:
        self._name = name
        self._error = error

    @property
    def name(self) -> str:
        return self._name

    @property
    def capabilities(self) -> list[str]:
        return ["reasoning"]

    async def complete(self, request: ProviderRequest) -> ProviderResponse:
        raise self._error

    async def stream(self, request: ProviderRequest):
        raise self._error
        yield  # make it a generator

    async def health(self) -> bool:
        return False


@pytest.fixture
def request_() -> ProviderRequest:
    return ProviderRequest(
        messages=[ProviderMessage(role="user", content="hello")]
    )


@pytest.mark.asyncio
async def test_single_provider_returns_response(request_):
    gw = ProviderGateway()
    gw.register(_OkProvider("p1"), priority=10)
    resp = await gw.complete(request_)
    assert resp.provider_name == "p1"
    assert resp.content == "ok"


@pytest.mark.asyncio
async def test_fallback_on_timeout(request_):
    gw = ProviderGateway()
    gw.register(_FailProvider("p1", ProviderTimeoutError("timeout")), priority=10)
    gw.register(_OkProvider("p2"), priority=20)
    resp = await gw.complete(request_)
    assert resp.provider_name == "p2"


@pytest.mark.asyncio
async def test_no_retry_on_auth_error(request_):
    p1 = _FailProvider("p1", AuthenticationError("bad key"))
    p2 = _OkProvider("p2")
    gw = ProviderGateway()
    gw.register(p1, priority=10)
    gw.register(p2, priority=20)
    resp = await gw.complete(request_)
    # Should fall through to p2 immediately (no retries on auth error)
    assert resp.provider_name == "p2"


@pytest.mark.asyncio
async def test_capability_routing(request_):
    p_no_vision = _OkProvider("p1", caps=["reasoning"])
    p_vision = _OkProvider("p2", caps=["reasoning", "vision"])
    gw = ProviderGateway()
    gw.register(p_no_vision, priority=10)
    gw.register(p_vision, priority=20)

    vision_req = ProviderRequest(
        messages=[ProviderMessage(role="user", content="look at this")],
        required_capabilities=["vision"],
    )
    resp = await gw.complete(vision_req)
    assert resp.provider_name == "p2"


@pytest.mark.asyncio
async def test_no_provider_raises(request_):
    from jarvis.providers.base import ProviderError
    gw = ProviderGateway()
    with pytest.raises(ProviderError):
        await gw.complete(request_)


@pytest.mark.asyncio
async def test_stats_tracks_calls(request_):
    p = _OkProvider("p1")
    gw = ProviderGateway()
    gw.register(p, priority=10)
    await gw.complete(request_)
    await gw.complete(request_)
    stats = gw.stats()
    assert stats[0]["total_calls"] == 2
    assert stats[0]["total_tokens"] == 30
