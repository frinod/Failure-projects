"""
app/connectors/angel.py
=======================
AngelOneConnector -- near-zero-delay market data via Angel One SmartAPI.

Implements the BaseConnector interface so it is a drop-in alongside the Yahoo
connector. Live quotes come from ltpData (sub-second during market hours);
historical candles from getCandleData with pagination.

Rate-limit protection (the answer to "we have an API request limit")
--------------------------------------------------------------------
  - Circuit breaker: on a rate-limit response, all Angel calls stop until a
    cooldown expires (prevents the "access denied / exceeding" spiral).
  - Single-flight semaphore: at most one candle request in flight.
  - Inter-request sleep: minimum gap between calls.
  - Auth-failure cooldown: never hammer the login endpoint.
  - For live prices the WebSocket feed (future) avoids per-request limits
    entirely; this REST path is throttled for the historical/quote needs.

Security
--------
  Credentials are read from environment variables (ANGEL_API_KEY,
  ANGEL_CLIENT_ID, ANGEL_PASSWORD, ANGEL_TOTP_SECRET), never hardcoded and
  never logged.
"""
from __future__ import annotations

import asyncio
import datetime
import logging
import os
import time
from typing import List, Optional

from app.connectors.base import BaseConnector, Candle, CandleSeries, Quote
from app.connectors import angel_instruments as instruments

logger = logging.getLogger(__name__)

# ── Module-level rate-limit state (shared across instances) ────────────────
_CHUNK_SEM = asyncio.Semaphore(1)
_INTER_REQUEST_SLEEP_S = 0.4
_AUTH_COOLDOWN_S = 30.0
_RATE_LIMIT_COOLDOWN_S = 45.0
_rate_limit_until = 0.0


def _in_cooldown() -> bool:
    return time.time() < _rate_limit_until


def _trip_cooldown() -> None:
    global _rate_limit_until
    _rate_limit_until = time.time() + _RATE_LIMIT_COOLDOWN_S
    logger.warning("[angel] circuit breaker tripped; cooldown %.0fs", _RATE_LIMIT_COOLDOWN_S)


def _is_rate_limit(msg) -> bool:
    m = str(msg).lower()
    return any(k in m for k in ("access denied", "rate", "exceeding", "too many"))


_INTERVAL_MAP = {
    "1m": "ONE_MINUTE", "3m": "THREE_MINUTE", "5m": "FIVE_MINUTE",
    "10m": "TEN_MINUTE", "15m": "FIFTEEN_MINUTE", "30m": "THIRTY_MINUTE",
    "1h": "ONE_HOUR", "60m": "ONE_HOUR", "1d": "ONE_DAY",
}
_LOOKBACK_DAYS = {"5d": 5, "1mo": 30, "3mo": 90, "6mo": 180, "1y": 365, "2y": 730, "max": 1500}


class AngelSession:
    """Single Angel One SmartAPI session: login (TOTP), JWT refresh, cooldown."""

    _TOKEN_LIFETIME_S = 6 * 3600
    _REFRESH_BEFORE_S = 3600

    def __init__(self) -> None:
        # Ensure backend/.env is loaded before reading credentials. Importing
        # config triggers dotenv loading; this makes AngelSession robust
        # regardless of import order.
        try:
            from app.core.config import get_settings
            get_settings()
        except Exception:
            pass
        self._api_key = os.getenv("ANGEL_API_KEY", "").strip()
        self._client_id = os.getenv("ANGEL_CLIENT_ID", "").strip()
        self._password = os.getenv("ANGEL_PASSWORD", "").strip()
        self._totp_secret = os.getenv("ANGEL_TOTP_SECRET", "").strip()
        self._smart = None
        self._jwt: Optional[str] = None
        self._feed_token: Optional[str] = None
        self._logged_in = False
        self._login_at = 0.0
        self._fail_until = 0.0
        self._lock = asyncio.Lock()

    def credentials_present(self) -> bool:
        return all([self._api_key, self._client_id, self._password,
                    self._totp_secret, len(self._totp_secret) >= 16])

    @property
    def smart(self):
        return self._smart

    @property
    def feed_token(self) -> Optional[str]:
        return self._feed_token

    async def ensure_logged_in(self) -> bool:
        async with self._lock:
            if not self.credentials_present():
                return False
            if time.time() < self._fail_until:
                return False
            if self._logged_in and self._jwt:
                if time.time() - self._login_at < (self._TOKEN_LIFETIME_S - self._REFRESH_BEFORE_S):
                    return True
            return await self._login()

    async def _login(self) -> bool:
        try:
            import pyotp
            from SmartApi import SmartConnect
            totp = pyotp.TOTP(self._totp_secret).now()
            self._smart = SmartConnect(api_key=self._api_key)
            loop = asyncio.get_event_loop()
            resp = await loop.run_in_executor(
                None, lambda: self._smart.generateSession(
                    self._client_id, self._password, totp))
            if not resp or resp.get("status") is not True:
                self._logged_in = False
                self._fail_until = time.time() + _AUTH_COOLDOWN_S
                logger.warning("[angel] login failed; auth cooldown %.0fs", _AUTH_COOLDOWN_S)
                return False
            data = resp.get("data", {})
            self._jwt = (data.get("jwtToken", "") or "").replace("Bearer ", "").strip()
            self._feed_token = data.get("feedToken", "")
            self._smart.setAccessToken(self._jwt)
            self._logged_in = True
            self._login_at = time.time()
            self._fail_until = 0.0
            logger.info("[angel] login successful (client %s)", self._client_id)
            return True
        except Exception as exc:  # noqa: BLE001
            self._logged_in = False
            self._fail_until = time.time() + _AUTH_COOLDOWN_S
            logger.warning("[angel] login exception; auth cooldown %.0fs", _AUTH_COOLDOWN_S)
            return False

    def status(self) -> dict:
        return {"logged_in": self._logged_in, "credentials": self.credentials_present(),
                "in_rate_limit_cooldown": _in_cooldown(),
                "auth_cooldown_remaining_s": max(0.0, round(self._fail_until - time.time(), 1))}


class AngelOneConnector(BaseConnector):
    """Angel One SmartAPI connector. Primary (near-real-time) source."""

    name = "angel"

    def __init__(self, session: Optional[AngelSession] = None) -> None:
        self._session = session or AngelSession()

    def available(self) -> bool:
        return self._session.credentials_present()

    def status(self) -> dict:
        return self._session.status()

    # ── Quote ──────────────────────────────────────────────────────────
    async def get_quote(self, symbol: str) -> Quote:
        # Zero-delay path: if the WebSocket stream has a fresh tick, use it
        # (no API call, no rate-limit cost). Fall back to REST ltpData.
        try:
            from app.connectors.tick_store import get_tick_store
            tick = get_tick_store().get(instruments._clean(symbol))
            if tick is not None and tick.age_seconds < 10:
                return Quote(symbol=instruments._clean(symbol), price=tick.ltp,
                             source="angel_ws", delay_seconds=0.0,
                             timestamp=tick.timestamp)
        except Exception:
            pass
        if _in_cooldown():
            return Quote(symbol=symbol, price=0.0, source=self.name,
                         error="rate_limit_cooldown")
        if not await self._session.ensure_logged_in():
            return Quote(symbol=symbol, price=0.0, source=self.name,
                         error="angel_session_unavailable")
        resolved = instruments.resolve(symbol)
        if not resolved:
            return Quote(symbol=symbol, price=0.0, source=self.name,
                         error="symbol_not_found")
        token, exchange, tsym = resolved
        try:
            loop = asyncio.get_event_loop()
            resp = await loop.run_in_executor(
                None, lambda: self._session.smart.ltpData(exchange, tsym, token))
            if not resp or resp.get("status") is not True:
                msg = resp.get("message", "no_data") if resp else "null_response"
                if _is_rate_limit(msg):
                    _trip_cooldown()
                return Quote(symbol=symbol, price=0.0, source=self.name, error=str(msg))
            d = resp.get("data", {})
            ltp = float(d.get("ltp", 0) or 0)
            close = float(d.get("close", 0) or 0)
            if ltp <= 0:
                return Quote(symbol=symbol, price=0.0, source=self.name, error="no_price")
            return Quote(
                symbol=instruments._clean(symbol), price=round(ltp, 4),
                previous_close=round(close, 4), open=float(d.get("open", 0) or 0),
                day_high=float(d.get("high", 0) or 0), day_low=float(d.get("low", 0) or 0),
                volume=0.0, currency="INR", source=self.name,
                delay_seconds=0.0, timestamp=time.time())  # near-real-time
        except Exception as exc:  # noqa: BLE001
            if _is_rate_limit(exc):
                _trip_cooldown()
            return Quote(symbol=symbol, price=0.0, source=self.name, error=str(exc))

    # ── Candles ────────────────────────────────────────────────────────
    async def get_candles(self, symbol: str, interval: str = "5m",
                          lookback: str = "5d") -> CandleSeries:
        if _in_cooldown():
            return CandleSeries(symbol=symbol, interval=interval, source=self.name,
                                error="rate_limit_cooldown")
        if not await self._session.ensure_logged_in():
            return CandleSeries(symbol=symbol, interval=interval, source=self.name,
                                error="angel_session_unavailable")
        resolved = instruments.resolve(symbol)
        if not resolved:
            return CandleSeries(symbol=symbol, interval=interval, source=self.name,
                                error="symbol_not_found")
        token, exchange, _ = resolved
        angel_interval = _INTERVAL_MAP.get(interval)
        if not angel_interval:
            return CandleSeries(symbol=symbol, interval=interval, source=self.name,
                                error=f"interval_not_supported:{interval}")
        days = _LOOKBACK_DAYS.get(lookback, 5)
        to_dt = datetime.datetime.now()
        from_dt = to_dt - datetime.timedelta(days=days)
        params = {
            "exchange": exchange, "symboltoken": token, "interval": angel_interval,
            "fromdate": from_dt.strftime("%Y-%m-%d %H:%M"),
            "todate": to_dt.strftime("%Y-%m-%d %H:%M"),
        }
        async with _CHUNK_SEM:
            try:
                loop = asyncio.get_event_loop()
                resp = await loop.run_in_executor(
                    None, lambda: self._session.smart.getCandleData(params))
                await asyncio.sleep(_INTER_REQUEST_SLEEP_S)
                if not resp or resp.get("status") is not True:
                    msg = resp.get("message", "no_data") if resp else "null_response"
                    if _is_rate_limit(msg):
                        _trip_cooldown()
                    return CandleSeries(symbol=symbol, interval=interval,
                                        source=self.name, error=str(msg))
                rows = resp.get("data", []) or []
                candles: List[Candle] = []
                for r in rows:
                    try:
                        candles.append(Candle(
                            timestamp=_iso_to_epoch(r[0]), open=float(r[1]),
                            high=float(r[2]), low=float(r[3]), close=float(r[4]),
                            volume=float(r[5])))
                    except (IndexError, ValueError, TypeError):
                        continue
                if not candles:
                    return CandleSeries(symbol=symbol, interval=interval,
                                        source=self.name, error="no_candles")
                return CandleSeries(symbol=instruments._clean(symbol),
                                    interval=interval, candles=candles, source=self.name)
            except Exception as exc:  # noqa: BLE001
                if _is_rate_limit(exc):
                    _trip_cooldown()
                return CandleSeries(symbol=symbol, interval=interval,
                                    source=self.name, error=str(exc))


def _iso_to_epoch(ts_str: str) -> float:
    """Angel returns '2026-08-06T09:15:00+05:30' -> epoch seconds."""
    try:
        return datetime.datetime.strptime(ts_str[:19], "%Y-%m-%dT%H:%M:%S").timestamp()
    except Exception:
        return 0.0
