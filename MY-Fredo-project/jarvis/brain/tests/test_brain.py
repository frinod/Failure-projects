from __future__ import annotations

import pytest

from jarvis.brain.brain import Brain
from jarvis.kernel.config import Config
from jarvis.providers.base import (
    IProvider,
    ProviderRequest,
    ProviderResponse,
    TokenUsage,
)
from jarvis.providers.gateway import ProviderGateway


class _MockProvider(IProvider):
    def __init__(self, reply: str = "I am JARVIS.") -> None:
        self._reply = reply

    @property
    def name(self) -> str:
        return "mock"

    @property
    def capabilities(self) -> list[str]:
        return ["reasoning"]

    async def complete(self, request: ProviderRequest) -> ProviderResponse:
        return ProviderResponse(
            content=self._reply,
            provider_name="mock",
            model="mock-model",
            usage=TokenUsage(prompt_tokens=5, completion_tokens=5, total_tokens=10),
            latency_ms=10.0,
        )

    async def stream(self, request: ProviderRequest):
        for word in self._reply.split():
            yield word + " "

    async def health(self) -> bool:
        return True


def _make_brain(reply: str = "I am JARVIS.") -> Brain:
    gw = ProviderGateway()
    gw.register(_MockProvider(reply), priority=10)
    config = Config(_env_file=None)  # type: ignore[call-arg]
    return Brain(gateway=gw, config=config, memory=None)


@pytest.mark.asyncio
async def test_respond_returns_content():
    brain = _make_brain("Hello, I am JARVIS.")
    resp = await brain.respond("Hello")
    assert resp["content"] == "Hello, I am JARVIS."
    assert resp["provider"] == "mock"
    assert resp["tokens"] == 10


@pytest.mark.asyncio
async def test_stream_respond_yields_chunks():
    brain = _make_brain("one two three")
    chunks = []
    async for chunk in brain.stream_respond("hello"):
        chunks.append(chunk)
    assert len(chunks) > 0
    assert "".join(chunks).strip() == "one two three"


@pytest.mark.asyncio
async def test_keyword_fallback_no_provider():
    gw = ProviderGateway()
    config = Config(_env_file=None)  # type: ignore[call-arg]
    brain = Brain(gateway=gw, config=config)
    resp = await brain.respond("hello")
    assert "fallback" in resp["provider"]
    assert len(resp["content"]) > 0


@pytest.mark.asyncio
async def test_keyword_fallback_status():
    gw = ProviderGateway()
    config = Config(_env_file=None)  # type: ignore[call-arg]
    brain = Brain(gateway=gw, config=config)
    resp = await brain.respond("status")
    assert "online" in resp["content"].lower()


@pytest.mark.asyncio
async def test_memory_records_turns(tmp_path):
    from jarvis.memory.db import init_db
    from jarvis.memory.memory import build_memory

    db = str(tmp_path / "test.db")
    await init_db(db)
    memory = build_memory(db)

    brain = _make_brain("reply")
    brain._memory = memory

    await brain.respond("turn 1")
    await brain.respond("turn 2")

    turns = memory.working.get_turns()
    assert len(turns) == 4  # 2 user + 2 assistant


@pytest.mark.asyncio
async def test_memory_context_injected(tmp_path):
    from jarvis.memory.db import init_db
    from jarvis.memory.memory import build_memory

    db = str(tmp_path / "test.db")
    await init_db(db)
    memory = build_memory(db)
    await memory.preferences.set("jarvis.name", "Eduardo")

    brain = _make_brain()
    brain._memory = memory

    messages = await brain._build_messages("hello")
    system_prompt = messages[0].content
    assert "Eduardo" in system_prompt
