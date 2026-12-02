"""
app/core/events.py
==================
A tiny in-process async event bus used by the continuous-monitoring agents
to broadcast market updates and by the debate layer to publish rulings.

Pure in-memory, no persistence. Handlers never crash the publisher.
"""
from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List

logger = logging.getLogger(__name__)

Handler = Callable[["Event"], Awaitable[None]]


@dataclass
class Event:
    """One event on the bus."""
    type: str
    payload: Dict[str, Any] = field(default_factory=dict)


class EventBus:
    """In-process async publish/subscribe bus."""

    def __init__(self) -> None:
        self._subs: Dict[str, List[Handler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: Handler) -> None:
        self._subs[event_type].append(handler)

    async def publish(self, event: Event) -> None:
        """Dispatch to all handlers. A failing handler never blocks others."""
        for handler in list(self._subs.get(event.type, [])):
            try:
                await handler(event)
            except Exception as exc:  # noqa: BLE001 - bus must not crash
                logger.debug("event handler for %s failed: %s", event.type, exc)


_bus: EventBus | None = None


def get_event_bus() -> EventBus:
    global _bus
    if _bus is None:
        _bus = EventBus()
    return _bus
