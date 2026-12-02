"""
app/connectors/tick_store.py
============================
Tick store for live WebSocket price pushes.

Backends
--------
  - InMemoryTickStore: a plain dict (default, zero dependencies).
  - RedisTickStore: used only if `redis` is installed AND a server is
    reachable; otherwise we fall back to in-memory automatically.

The store holds the latest tick per symbol so agents read the freshest price
in O(1) without any API call -- this is what makes live reads "instant" and
rate-limit-free: the WebSocket writes, everything else reads.

Honesty note
------------
  Redis is optional. For a single-process app the in-memory store is
  sufficient and faster. Redis matters when multiple processes must share the
  tick feed. get_tick_store() picks Redis only if truly available.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Dict, Optional

logger = logging.getLogger(__name__)


@dataclass
class Tick:
    symbol: str
    ltp: float
    timestamp: float
    token: str = ""

    @property
    def age_seconds(self) -> float:
        return time.time() - self.timestamp

    def to_dict(self) -> dict:
        return {"symbol": self.symbol, "ltp": self.ltp,
                "timestamp": self.timestamp, "age_seconds": round(self.age_seconds, 3),
                "token": self.token}


class InMemoryTickStore:
    """Latest-tick-per-symbol store backed by a dict."""

    backend = "memory"

    def __init__(self) -> None:
        self._ticks: Dict[str, Tick] = {}

    def set(self, tick: Tick) -> None:
        self._ticks[tick.symbol.upper()] = tick

    def get(self, symbol: str) -> Optional[Tick]:
        return self._ticks.get(symbol.upper())

    def all(self) -> Dict[str, Tick]:
        return dict(self._ticks)

    def clear(self) -> None:
        self._ticks.clear()


class RedisTickStore:
    """Redis-backed tick store (JSON per symbol). Used only when available."""

    backend = "redis"

    def __init__(self, client) -> None:
        self._r = client
        self._prefix = "pt:tick:"

    def set(self, tick: Tick) -> None:
        import json
        try:
            self._r.set(self._prefix + tick.symbol.upper(), json.dumps(tick.to_dict()))
        except Exception as exc:  # noqa: BLE001
            logger.debug("redis set failed: %s", exc)

    def get(self, symbol: str) -> Optional[Tick]:
        import json
        try:
            raw = self._r.get(self._prefix + symbol.upper())
            if not raw:
                return None
            d = json.loads(raw)
            return Tick(symbol=d["symbol"], ltp=d["ltp"],
                        timestamp=d["timestamp"], token=d.get("token", ""))
        except Exception as exc:  # noqa: BLE001
            logger.debug("redis get failed: %s", exc)
            return None

    def all(self) -> Dict[str, Tick]:
        out: Dict[str, Tick] = {}
        try:
            for key in self._r.scan_iter(self._prefix + "*"):
                sym = key.decode().split(self._prefix)[-1] if isinstance(key, bytes) \
                    else key.split(self._prefix)[-1]
                t = self.get(sym)
                if t:
                    out[sym] = t
        except Exception as exc:  # noqa: BLE001
            logger.debug("redis scan failed: %s", exc)
        return out

    def clear(self) -> None:
        try:
            for key in self._r.scan_iter(self._prefix + "*"):
                self._r.delete(key)
        except Exception:
            pass


def _try_redis():
    """Return a connected redis client, or None if unavailable."""
    import os
    url = os.getenv("PT_REDIS_URL", "").strip()
    if not url:
        return None
    try:
        import redis  # type: ignore
        client = redis.from_url(url, socket_connect_timeout=1)
        client.ping()
        return client
    except Exception as exc:  # noqa: BLE001
        logger.info("[tick_store] Redis configured but unreachable (%s); using memory", exc)
        return None


_store = None


def get_tick_store():
    """
    Singleton tick store. Uses Redis only if PT_REDIS_URL is set AND the server
    responds; otherwise an in-memory store. Never raises.
    """
    global _store
    if _store is None:
        client = _try_redis()
        _store = RedisTickStore(client) if client is not None else InMemoryTickStore()
        logger.info("[tick_store] backend=%s", _store.backend)
    return _store
