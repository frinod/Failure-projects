from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Awaitable, Callable, Optional
import uuid


@dataclass
class KernelEvent:
    type: str
    payload: dict[str, Any] = field(default_factory=dict)
    trace_id: str = field(default_factory=lambda: str(uuid.uuid4()))


Handler = Callable[[KernelEvent], Awaitable[None]]
Unsubscribe = Callable[[], None]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: Handler) -> Unsubscribe:
        self._handlers[event_type].append(handler)

        def _unsub() -> None:
            self._handlers[event_type].remove(handler)

        return _unsub

    async def publish(self, event: KernelEvent) -> None:
        handlers = list(self._handlers.get(event.type, []))
        if handlers:
            await asyncio.gather(*[h(event) for h in handlers], return_exceptions=True)

    def publish_sync(self, event: KernelEvent) -> None:
        """Fire-and-forget from sync context."""
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.publish(event))
        except RuntimeError:
            asyncio.run(self.publish(event))


@lru_cache(maxsize=1)
def get_event_bus() -> EventBus:
    return EventBus()
