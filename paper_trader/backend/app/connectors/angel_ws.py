"""
app/connectors/angel_ws.py
==========================
Angel One SmartWebSocketV2 tick subscriber (Phase 1 "zero-delay" streaming).

Opens ONE WebSocket connection and subscribes to the whole universe. The
exchange pushes ticks; we write the latest LTP per symbol into the tick store.
This is what removes per-request rate limits for live prices: no polling, just
one subscription receiving pushes.

Honesty note
------------
  Ticks only flow during market hours (NSE 09:15-15:30 IST, trading days).
  On weekends/holidays the socket connects but receives nothing -- that is
  expected, not a bug. The structure is testable offline; live ticks require
  market hours to observe.

The SmartWebSocketV2 client is blocking, so it runs in a daemon thread. Start
is non-blocking; stop() closes the socket.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Dict, List, Optional

from app.connectors import angel_instruments as instruments
from app.connectors.tick_store import Tick, get_tick_store

logger = logging.getLogger(__name__)

# SmartWebSocketV2 mode: 1=LTP, 2=Quote, 3=SnapQuote. LTP is lightest.
_MODE_LTP = 1
_EXCHANGE_NSE = 1  # nse_cm


class AngelTickStream:
    """Subscribes to Angel One live ticks for a list of symbols."""

    def __init__(self, session, symbols: List[str]) -> None:
        self._session = session
        self._symbols = symbols
        self._ws = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._connected = False
        self._token_to_symbol: Dict[str, str] = {}
        self._store = get_tick_store()
        self._last_error: Optional[str] = None

    # ── Status ─────────────────────────────────────────────────────────
    def status(self) -> dict:
        return {
            "running": self._running, "connected": self._connected,
            "subscribed_symbols": len(self._token_to_symbol),
            "store_backend": self._store.backend, "last_error": self._last_error,
        }

    # ── Lifecycle ──────────────────────────────────────────────────────
    async def start(self) -> bool:
        """Authenticate, build the token list, and launch the socket thread."""
        if self._running:
            return True
        if not await self._session.ensure_logged_in():
            self._last_error = "angel session unavailable"
            return False

        token_list_tokens: List[str] = []
        for sym in self._symbols:
            resolved = instruments.resolve(sym)
            if resolved:
                token, _exch, _tsym = resolved
                token_list_tokens.append(token)
                self._token_to_symbol[token] = instruments._clean(sym)
        if not token_list_tokens:
            self._last_error = "no resolvable symbols"
            return False

        try:
            from SmartApi.smartWebSocketV2 import SmartWebSocketV2
        except Exception as exc:  # noqa: BLE001
            self._last_error = f"SmartWebSocketV2 import failed: {exc}"
            logger.warning("[angel_ws] %s", self._last_error)
            return False

        jwt = getattr(self._session, "_jwt", None)
        feed = self._session.feed_token
        api_key = getattr(self._session, "_api_key", "")
        client_id = getattr(self._session, "_client_id", "")
        if not all([jwt, feed, api_key, client_id]):
            self._last_error = "missing auth tokens for websocket"
            return False

        self._ws = SmartWebSocketV2(jwt, api_key, client_id, feed)
        token_list = [{"exchangeType": _EXCHANGE_NSE, "tokens": token_list_tokens}]

        def _on_open(wsapp):
            self._connected = True
            logger.info("[angel_ws] connected; subscribing %d tokens", len(token_list_tokens))
            self._ws.subscribe("pt_stream", _MODE_LTP, token_list)

        def _on_data(wsapp, message):
            self._handle_tick(message)

        def _on_error(wsapp, error):
            self._last_error = str(error)
            logger.debug("[angel_ws] error: %s", error)

        def _on_close(wsapp):
            self._connected = False
            logger.info("[angel_ws] closed")

        self._ws.on_open = _on_open
        self._ws.on_data = _on_data
        self._ws.on_error = _on_error
        self._ws.on_close = _on_close

        self._running = True
        self._thread = threading.Thread(target=self._run_socket, daemon=True,
                                        name="angel-ws")
        self._thread.start()
        return True

    def _run_socket(self) -> None:
        try:
            self._ws.connect()
        except Exception as exc:  # noqa: BLE001
            self._last_error = str(exc)
            logger.warning("[angel_ws] socket thread ended: %s", exc)
        finally:
            self._running = False
            self._connected = False

    def _handle_tick(self, message) -> None:
        """Parse a tick push and write the latest LTP to the store."""
        try:
            if isinstance(message, dict):
                token = str(message.get("token", "")).strip()
                # Angel sends LTP scaled by 100 (paise) for equities.
                raw_ltp = message.get("last_traded_price") or message.get("ltp") or 0
                ltp = float(raw_ltp) / 100.0 if raw_ltp else 0.0
                symbol = self._token_to_symbol.get(token, token)
                if ltp > 0:
                    self._store.set(Tick(symbol=symbol, ltp=round(ltp, 4),
                                         timestamp=time.time(), token=token))
        except Exception as exc:  # noqa: BLE001
            logger.debug("[angel_ws] tick parse failed: %s", exc)

    def stop(self) -> None:
        self._running = False
        try:
            if self._ws is not None:
                self._ws.close_connection()
        except Exception:
            pass


_stream: Optional[AngelTickStream] = None


def get_tick_stream(session=None, symbols: Optional[List[str]] = None) -> AngelTickStream:
    global _stream
    if _stream is None:
        from app.connectors.angel import AngelSession
        from app.core.config import get_settings
        _stream = AngelTickStream(session or AngelSession(),
                                  symbols or get_settings().universe)
    return _stream
