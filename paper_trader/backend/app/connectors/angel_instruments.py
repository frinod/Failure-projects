"""
app/connectors/angel_instruments.py
===================================
Symbol -> (token, exchange, trading_symbol) resolution for Angel One.

Angel One's ltpData / getCandleData require a numeric instrument token, not a
ticker. The full instrument master is a large JSON published by Angel One; we
fetch it once and cache it on disk. If the fetch fails, we fall back to a small
built-in token map covering the default universe so the connector still works.

No credentials needed for the instrument master (it's a public file).
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)

_MASTER_URL = ("https://margincalculator.angelbroking.com/OpenAPI_File/files/"
               "OpenAPIScripMaster.json")
_CACHE_PATH = Path(__file__).resolve().parents[2] / "data" / "angel_instruments.json"
_CACHE_TTL_S = 24 * 3600  # refresh daily

# Built-in fallback tokens (NSE EQ) for the default universe. Verified against
# the Angel One scrip master. Used only if the master fetch fails.
_FALLBACK_TOKENS: Dict[str, str] = {
    "RELIANCE": "2885", "TCS": "11536", "INFY": "1594", "HDFCBANK": "1333",
    "ICICIBANK": "4963", "SBIN": "3045", "ITC": "1660", "LT": "11483",
    "AXISBANK": "5900", "HINDUNILVR": "1394",
}

_index: Optional[Dict[str, Tuple[str, str, str]]] = None


def _clean(symbol: str) -> str:
    return symbol.replace(".NS", "").replace(".BO", "").strip().upper()


def _load_master() -> Dict[str, Tuple[str, str, str]]:
    """Build a {SYMBOL: (token, exchange, trading_symbol)} index for NSE equities."""
    # Try disk cache first.
    try:
        if _CACHE_PATH.exists() and (time.time() - _CACHE_PATH.stat().st_mtime) < _CACHE_TTL_S:
            raw = json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
            return _index_from_raw(raw)
    except Exception as exc:
        logger.debug("instrument cache read failed: %s", exc)

    # Fetch fresh.
    try:
        import httpx
        resp = httpx.get(_MASTER_URL, timeout=30.0)
        resp.raise_for_status()
        raw = resp.json()
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _CACHE_PATH.write_text(json.dumps(raw), encoding="utf-8")
        return _index_from_raw(raw)
    except Exception as exc:
        logger.warning("instrument master fetch failed (%s); using fallback tokens", exc)
        return {sym: (tok, "NSE", f"{sym}-EQ") for sym, tok in _FALLBACK_TOKENS.items()}


def _index_from_raw(raw) -> Dict[str, Tuple[str, str, str]]:
    idx: Dict[str, Tuple[str, str, str]] = {}
    for row in raw:
        try:
            if row.get("exch_seg") != "NSE":
                continue
            tsym = row.get("symbol", "")           # e.g. "RELIANCE-EQ"
            if not tsym.endswith("-EQ"):
                continue
            name = tsym[:-3].upper()               # "RELIANCE"
            idx[name] = (str(row.get("token", "")), "NSE", tsym)
        except Exception:
            continue
    # Ensure fallback universe is always present.
    for sym, tok in _FALLBACK_TOKENS.items():
        idx.setdefault(sym, (tok, "NSE", f"{sym}-EQ"))
    return idx


def resolve(symbol: str) -> Optional[Tuple[str, str, str]]:
    """Return (token, exchange, trading_symbol) for a symbol, or None."""
    global _index
    if _index is None:
        _index = _load_master()
    return _index.get(_clean(symbol))
