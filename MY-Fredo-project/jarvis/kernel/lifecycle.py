from __future__ import annotations

from enum import Enum
from functools import lru_cache

from jarvis.kernel.event_bus import EventBus, KernelEvent, get_event_bus
from jarvis.kernel.logging import get_logger

logger = get_logger("kernel.lifecycle")


class Phase(str, Enum):
    OFFLINE = "offline"
    BOOTING = "booting"
    DORMANT = "dormant"
    LISTENING = "listening"
    THINKING = "thinking"
    EXECUTING = "executing"
    SPEAKING = "speaking"


_VALID_TRANSITIONS: dict[Phase, set[Phase]] = {
    Phase.OFFLINE:    {Phase.BOOTING},
    Phase.BOOTING:    {Phase.DORMANT, Phase.OFFLINE},
    Phase.DORMANT:    {Phase.LISTENING, Phase.OFFLINE},
    Phase.LISTENING:  {Phase.THINKING, Phase.DORMANT},
    Phase.THINKING:   {Phase.EXECUTING, Phase.SPEAKING, Phase.DORMANT},
    Phase.EXECUTING:  {Phase.SPEAKING, Phase.THINKING, Phase.DORMANT},
    Phase.SPEAKING:   {Phase.DORMANT, Phase.LISTENING},
}


class Lifecycle:
    def __init__(self, bus: EventBus) -> None:
        self._phase = Phase.OFFLINE
        self._bus = bus

    @property
    def phase(self) -> Phase:
        return self._phase

    async def transition(self, target: Phase) -> None:
        allowed = _VALID_TRANSITIONS.get(self._phase, set())
        if target not in allowed:
            logger.warning(
                "invalid_phase_transition",
                current=self._phase,
                target=target,
            )
            return
        prev = self._phase
        self._phase = target
        logger.info("phase_transition", from_phase=prev, to_phase=target)
        await self._bus.publish(
            KernelEvent(
                type="phase_changed",
                payload={"from": prev, "to": target},
            )
        )

    async def boot(self) -> None:
        await self.transition(Phase.BOOTING)
        await self.transition(Phase.DORMANT)

    async def shutdown(self) -> None:
        await self.transition(Phase.OFFLINE)


@lru_cache(maxsize=1)
def get_lifecycle() -> Lifecycle:
    return Lifecycle(get_event_bus())
