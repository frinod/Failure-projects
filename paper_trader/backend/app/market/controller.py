"""
app/market/controller.py
========================
StateController -- the market-state machine (Phase 1 switcher + Phase 2 glue).

Polls the MarketClock and switches behaviour:

  OPEN      -> run the live evaluation loop (screens the universe using the
               existing analysis pipeline via the polling connector).
  PRE_OPEN  -> idle (prepare, no trading).
  CLOSED /
  WEEKEND /
  HOLIDAY   -> run the Time Machine optimizer ONCE per closed period, then idle
               until the next open.

Honesty / scope notes
---------------------
  - "Live ticks via WebSocket + Redis cache" (from the spec) are NOT present:
    there is no broker tick feed and no Redis here. Live mode uses the existing
    delayed polling connector. The hooks (on_live_tick / live evaluation) are
    isolated so a real WebSocket + Redis layer can replace the polling loop
    without touching the state machine.
  - The controller is async and cooperative; stop() ends the loop cleanly.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.agents.pipeline import build_bundle
from app.agents.screening import BullBearScreener
from app.core.config import get_settings
from app.market.clock import MarketClock, MarketState, get_clock
from app.market.optimizer import TimeMachine, get_time_machine, load_params

logger = logging.getLogger(__name__)


@dataclass
class ControllerStatus:
    mode: str                         # live / idle / time_machine
    market_state: str
    last_optimized_at: Optional[float] = None
    last_live_scan_at: Optional[float] = None
    live_watchlist: List[Dict[str, Any]] = field(default_factory=list)
    running: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode, "market_state": self.market_state,
            "last_optimized_at": self.last_optimized_at,
            "last_live_scan_at": self.last_live_scan_at,
            "live_watchlist": self.live_watchlist, "running": self.running,
        }


class StateController:
    def __init__(self, clock: Optional[MarketClock] = None,
                 time_machine: Optional[TimeMachine] = None,
                 poll_interval_s: float = 30.0) -> None:
        self.settings = get_settings()
        self.clock = clock or get_clock()
        self.time_machine = time_machine or get_time_machine()
        self.poll_interval_s = poll_interval_s
        self._running = False
        self._optimized_this_close = False
        self.status = ControllerStatus(mode="idle", market_state="unknown")

    # ── One decision step (also used by tests) ────────────────────────

    async def step(self) -> ControllerStatus:
        """Evaluate the clock once and act accordingly. Returns current status."""
        st = self.clock.status()
        self.status.market_state = st.state.value

        if st.state is MarketState.OPEN:
            self._optimized_this_close = False  # reset for the next close
            self.status.mode = "live"
            await self._live_scan()
        elif st.state is MarketState.PRE_OPEN:
            self.status.mode = "idle"
        else:
            # CLOSED / WEEKEND / HOLIDAY -> Time Machine, once per close.
            self.status.mode = "time_machine"
            if not self._optimized_this_close:
                await self._run_time_machine()
                self._optimized_this_close = True
        return self.status

    # ── Live mode (polling connector; WebSocket/Redis would plug in here) ──

    async def _live_scan(self) -> None:
        """Screen the universe for bull/bear opportunities using live(ish) data."""
        watchlist: List[Dict[str, Any]] = []
        screener = BullBearScreener()
        for sym in self.settings.universe:
            try:
                bundle = await build_bundle(sym, interval="5m")
                report = await screener.run(bundle)
                screen = report.data.get("screen")
                if screen:
                    watchlist.append(screen)
            except Exception as exc:  # noqa: BLE001
                logger.debug("live scan failed for %s: %s", sym, exc)
        watchlist.sort(key=lambda s: s.get("opportunity_score", 0), reverse=True)
        self.status.live_watchlist = watchlist
        self.status.last_live_scan_at = time.time()

    # ── Time Machine mode ─────────────────────────────────────────────

    async def _run_time_machine(self) -> None:
        logger.info("market closed -> running Time Machine optimizer")
        params = await self.time_machine.optimize()
        self.status.last_optimized_at = params.optimised_at or time.time()
        logger.info("Time Machine done: %s", params.note)

    # ── Continuous loop ───────────────────────────────────────────────

    async def run(self) -> None:
        self._running = True
        self.status.running = True
        logger.info("StateController started (poll every %ss)", self.poll_interval_s)
        try:
            while self._running:
                await self.step()
                await asyncio.sleep(self.poll_interval_s)
        finally:
            self.status.running = False
            logger.info("StateController stopped")

    def stop(self) -> None:
        self._running = False


_controller: Optional[StateController] = None


def get_controller() -> StateController:
    global _controller
    if _controller is None:
        _controller = StateController()
    return _controller
