from __future__ import annotations

import pytest

from jarvis.kernel.config import Config
from jarvis.kernel.event_bus import EventBus, KernelEvent
from jarvis.kernel.lifecycle import Lifecycle, Phase


# ------------------------------------------------------------------
# Config
# ------------------------------------------------------------------

def test_config_defaults():
    config = Config(_env_file=None)  # type: ignore[call-arg]
    assert config.host == "127.0.0.1"
    assert config.port == 8787
    assert config.allow_writes is False
    assert config.allow_critical is False


def test_config_allowed_origins_list():
    config = Config(
        _env_file=None,  # type: ignore[call-arg]
        allowed_origins="http://localhost:5173,http://localhost:4173",
    )
    origins = config.allowed_origins_list()
    assert "http://localhost:5173" in origins
    assert "http://localhost:4173" in origins


def test_config_has_any_provider_false():
    config = Config(_env_file=None)  # type: ignore[call-arg]
    assert config.has_any_provider() is False


def test_config_has_any_provider_true():
    config = Config(_env_file=None, groq_api_key="gsk_test")  # type: ignore[call-arg]
    assert config.has_any_provider() is True


# ------------------------------------------------------------------
# EventBus
# ------------------------------------------------------------------

@pytest.mark.asyncio
async def test_event_bus_subscribe_and_publish():
    bus = EventBus()
    received = []

    async def handler(event: KernelEvent) -> None:
        received.append(event)

    bus.subscribe("test_event", handler)
    await bus.publish(KernelEvent(type="test_event", payload={"x": 1}))
    assert len(received) == 1
    assert received[0].payload["x"] == 1


@pytest.mark.asyncio
async def test_event_bus_unsubscribe():
    bus = EventBus()
    received = []

    async def handler(event: KernelEvent) -> None:
        received.append(event)

    unsub = bus.subscribe("test_event", handler)
    unsub()
    await bus.publish(KernelEvent(type="test_event"))
    assert len(received) == 0


@pytest.mark.asyncio
async def test_event_bus_no_handlers_no_error():
    bus = EventBus()
    await bus.publish(KernelEvent(type="unknown_event"))


# ------------------------------------------------------------------
# Lifecycle
# ------------------------------------------------------------------

@pytest.mark.asyncio
async def test_lifecycle_boot():
    bus = EventBus()
    lc = Lifecycle(bus)
    assert lc.phase == Phase.OFFLINE
    await lc.boot()
    assert lc.phase == Phase.DORMANT


@pytest.mark.asyncio
async def test_lifecycle_invalid_transition_ignored():
    bus = EventBus()
    lc = Lifecycle(bus)
    await lc.transition(Phase.SPEAKING)
    assert lc.phase == Phase.OFFLINE


@pytest.mark.asyncio
async def test_lifecycle_emits_phase_events():
    bus = EventBus()
    events = []

    async def handler(event: KernelEvent) -> None:
        events.append(event)

    bus.subscribe("phase_changed", handler)
    lc = Lifecycle(bus)
    await lc.boot()
    assert len(events) == 2
    assert events[0].payload["to"] == Phase.BOOTING
    assert events[1].payload["to"] == Phase.DORMANT
