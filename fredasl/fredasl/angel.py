"""Angel One market data. READ-ONLY by construction: this module only logs in and reads quotes, and contains no order code.

Credentials stay in the user's own .env file. They are read when the user presses Connect, are never stored here, and are never logged or returned.
"""
from __future__ import annotations
import os
import threading
import time

import requests

from . import market_clock as MC

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ENV = os.path.join(HERE, "angel.env")
JARVIS_ENV = os.path.join(os.path.dirname(HERE), "MY Jarvis project", "jarvis-os", "backend", ".env")
ENV_FILE = os.environ.get("ANGEL_ENV_FILE") or (PROJECT_ENV if os.path.exists(PROJECT_ENV) else JARVIS_ENV)
MASTER_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
CREDENTIALS = ("ANGEL_API_KEY", "ANGEL_CLIENT_ID", "ANGEL_PASSWORD", "ANGEL_TOTP_SECRET")
CHUNK = 50                  # Angel One's limit per quote request
POLL_OPEN_S, POLL_CLOSED_S = 3, 60


def read_credentials(path: str) -> dict:
    found = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            key, sep, value = line.partition("=")
            if sep and key.strip() in CREDENTIALS:
                found[key.strip()] = value.strip().strip("'\"")
    missing = [k for k in CREDENTIALS if not found.get(k)]
    if missing:
        raise ValueError("missing from the credentials file: " + ", ".join(missing))
    return found


def _smart_connect(api_key: str):
    from logzero import logger
    from SmartApi import SmartConnect
    logger.disabled = True                     # on an error the library logs the full login request, including the password
    return SmartConnect(api_key=api_key)


def _download_tokens() -> dict:
    rows = requests.get(MASTER_URL, timeout=90).json()
    return {r["symbol"][:-3]: str(r["token"]) for r in rows if r.get("exch_seg") == "NSE" and r.get("symbol", "").endswith("-EQ")}


def _totp(secret: str) -> str:
    import pyotp
    return pyotp.TOTP(secret).now()


class AngelData:
    def __init__(self, names: dict, env_path: str = ENV_FILE, connector=_smart_connect, tokens=_download_tokens, totp=_totp, pause: float = 1.1):
        self.names, self.env_path, self.pause = names, env_path, pause
        self._connector, self._tokens, self._totp = connector, tokens, totp
        self._api = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.connected = False
        self.connecting = False
        self.connected_at = None
        self.error = None
        self.by_token: dict = {}
        self.token_of: dict = {}
        self.on_quotes = None
        self.candle_pause = min(pause, 0.4)
        self.unmapped: list = []
        self.quotes: dict = {}

    def connect(self) -> dict:
        """Log in once, on the user's request. Failures report only a safe reason, never the request."""
        with self._lock:
            if self.connected:
                return self.snapshot()
            self.connecting, self.error = True, None
            try:
                known = self._tokens()
                self.token_of = {s: known[s] for s in self.names if s in known}
                self.by_token = {t: s for s, t in self.token_of.items()}
                self.unmapped = sorted(s for s in self.names if s not in known)
                if not self._login():
                    return self.snapshot()
                self.connected, self.connected_at = True, time.time()
                self._stop.clear()
                self.refresh()
                threading.Thread(target=self._poll, daemon=True, name="angel-quotes").start()
            except ValueError as e:
                self.error = str(e)
            except FileNotFoundError:
                self.error = f"Credentials file not found: {self.env_path}"
            except Exception as e:                     # noqa: BLE001 - the message could echo the request, so report only the type
                self.error = f"Could not connect ({type(e).__name__})"
            finally:
                self.connecting = False
            return self.snapshot()

    def _login(self) -> bool:
        creds = read_credentials(self.env_path)
        api = self._connector(creds["ANGEL_API_KEY"])
        resp = api.generateSession(creds["ANGEL_CLIENT_ID"], creds["ANGEL_PASSWORD"], self._totp(creds["ANGEL_TOTP_SECRET"]))
        if not resp or resp.get("status") is not True:
            self.error = "Angel One refused the login: " + str((resp or {}).get("message") or "no reason given")
            return False
        self._api = api
        return True

    def candles(self, symbol: str, interval: str, start, end) -> list:
        """Real candles as [time, open, high, low, close, volume]. Empty if Angel One will not supply them."""
        params = {"exchange": "NSE", "symboltoken": self.token_of[symbol], "interval": interval, "fromdate": start.strftime("%Y-%m-%d %H:%M"), "todate": end.strftime("%Y-%m-%d %H:%M")}
        for attempt in range(3):
            time.sleep(self.candle_pause * (attempt * 5 + 1))     # Angel One allows about three candle requests a second
            try:
                resp = self._api.getCandleData(params)
            except Exception:                          # noqa: BLE001 - usually a rate limit, so slow down and retry
                continue
            if resp and resp.get("status") is True:
                return resp.get("data") or []
        return []

    def refresh(self):
        tokens = list(self.by_token)
        now = time.time()
        updated = []
        for n in range(0, len(tokens), CHUNK):
            if n:
                time.sleep(self.pause)
            resp = self._api.getMarketData("FULL", {"NSE": tokens[n:n + CHUNK]})
            if not resp or resp.get("status") is not True:
                raise RuntimeError(str((resp or {}).get("message") or "no quote response"))
            for q in resp["data"]["fetched"]:
                sym = self.by_token.get(str(q.get("symbolToken")))
                if sym:
                    self.quotes[sym] = {"symbol": sym, "name": self.names[sym], "ltp": q.get("ltp"), "open": q.get("open"), "high": q.get("high"), "low": q.get("low"),
                                        "prev_close": q.get("close"), "change": q.get("netChange"), "change_pct": q.get("percentChange"), "volume": q.get("tradeVolume"),
                                        "last_trade": q.get("exchTradeTime"), "feed_time": q.get("exchFeedTime"), "upper_circuit": q.get("upperCircuit"),
                                        "lower_circuit": q.get("lowerCircuit"), "avg_price": q.get("avgPrice"), "received_at": now}
                    updated.append(self.quotes[sym])
        if self.on_quotes:
            self.on_quotes(updated)

    def _poll(self):
        while not self._stop.wait(POLL_OPEN_S if MC.status()["state"] != "CLOSED" else POLL_CLOSED_S):
            self.poll_once()

    def poll_once(self):
        try:
            self.refresh()
            self.error = None
        except Exception as e:                         # noqa: BLE001 - never echo the message: it could contain the request
            expired = "token" in str(e).lower() or "AG80" in str(e)
            self.error = f"Quote update failed ({type(e).__name__})"
            if expired:
                self._renew()

    def _renew(self):
        """Sessions end overnight. Renew with the login the owner already started; a refusal stops, so a bad password can't lock the account."""
        try:
            if self._login():
                self.error = None
            else:
                self.connected = False
                self._stop.set()
        except Exception as e:                         # noqa: BLE001
            self.error = f"Could not renew the Angel One session ({type(e).__name__})"

    def disconnect(self):
        self._stop.set()
        self.connected, self._api = False, None

    def snapshot(self) -> dict:
        now = time.time()
        rows = [{**q, "age_s": int(now - q["received_at"])} for q in self.quotes.values()]
        return {"connected": self.connected, "connecting": self.connecting, "error": self.error, "connected_at": self.connected_at, "watching": len(self.names),
                "unmapped": self.unmapped, "quotes": sorted(rows, key=lambda r: r["symbol"])}
