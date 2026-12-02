"""
app/api/market_intel.py
=======================
Public market-intelligence built from REAL data (indices, movers, heatmap).

Honesty
-------
  All figures come from the same (free, delayed) data layer as the rest of the
  app. Quotes carry a delay; this module does not claim real-time. Movers and
  the heatmap are computed from the configured universe only (not the whole
  market), which is stated in the response.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List

from app.connectors.registry import get_data_service
from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Index tickers (Yahoo symbols for Indian indices).
_INDICES = [
    ("NIFTY 50", "^NSEI"),
    ("SENSEX", "^BSESN"),
    ("BANK NIFTY", "^NSEBANK"),
    ("NIFTY IT", "^CNXIT"),
    ("INDIA VIX", "^INDIAVIX"),
]

# Minimal sector map for the heatmap (extend as the universe grows).
_SECTOR = {
    "RELIANCE": "Energy", "ONGC": "Energy", "BPCL": "Energy",
    "TCS": "IT", "INFY": "IT", "WIPRO": "IT", "HCLTECH": "IT", "TECHM": "IT",
    "HDFCBANK": "Banking", "ICICIBANK": "Banking", "SBIN": "Banking",
    "AXISBANK": "Banking", "KOTAKBANK": "Banking", "INDUSINDBK": "Banking",
    "ITC": "FMCG", "HINDUNILVR": "FMCG", "NESTLEIND": "FMCG", "BRITANNIA": "FMCG",
    "SUNPHARMA": "Pharma", "DRREDDY": "Pharma", "CIPLA": "Pharma", "DIVISLAB": "Pharma",
    "MARUTI": "Auto", "M&M": "Auto", "TATAMOTORS": "Auto", "EICHERMOT": "Auto",
    "TATASTEEL": "Metal", "JSWSTEEL": "Metal", "HINDALCO": "Metal", "COALINDIA": "Metal",
    "LT": "Infra", "ULTRACEMCO": "Infra", "GRASIM": "Infra",
    "BHARTIARTL": "Telecom",
}


async def get_indices() -> Dict[str, Any]:
    ds = get_data_service()

    async def one(name, ticker):
        q = await ds.get_quote(ticker, source="yahoo")  # indices via Yahoo
        return {"name": name, "ticker": ticker,
                "value": q.price if q.ok else None,
                "change": q.change if q.ok else None,
                "change_pct": q.change_pct if q.ok else None,
                "ok": q.ok}

    results = await asyncio.gather(*[one(n, t) for n, t in _INDICES])
    return {"indices": results,
            "note": "Delayed data (free source), not real-time."}


async def get_movers(top: int = 5) -> Dict[str, Any]:
    """Top gainers / losers / most-active computed from the universe."""
    ds = get_data_service()
    symbols = get_settings().universe

    async def q(sym):
        quote = await ds.get_quote(sym)
        if not quote.ok:
            return None
        return {"symbol": sym, "price": quote.price,
                "change_pct": quote.change_pct, "volume": quote.volume}

    rows = [r for r in await asyncio.gather(*[q(s) for s in symbols]) if r]
    gainers = sorted(rows, key=lambda r: r["change_pct"], reverse=True)[:top]
    losers = sorted(rows, key=lambda r: r["change_pct"])[:top]
    active = sorted(rows, key=lambda r: r["volume"], reverse=True)[:top]
    return {"gainers": gainers, "losers": losers, "most_active": active,
            "universe_size": len(symbols),
            "note": "Computed from the configured universe only, delayed data."}


async def get_heatmap() -> Dict[str, Any]:
    """Sector-wise average change% across the universe."""
    ds = get_data_service()
    symbols = get_settings().universe

    async def q(sym):
        quote = await ds.get_quote(sym)
        return (sym, quote.change_pct if quote.ok else None)

    pairs = await asyncio.gather(*[q(s) for s in symbols])
    sectors: Dict[str, List[float]] = {}
    tiles: List[Dict[str, Any]] = []
    for sym, chg in pairs:
        if chg is None:
            continue
        sec = _SECTOR.get(sym, "Other")
        sectors.setdefault(sec, []).append(chg)
        tiles.append({"symbol": sym, "sector": sec, "change_pct": chg})
    sector_avg = [{"sector": s, "avg_change_pct": round(sum(v) / len(v), 3),
                   "count": len(v)}
                  for s, v in sectors.items()]
    sector_avg.sort(key=lambda x: x["avg_change_pct"], reverse=True)
    return {"sectors": sector_avg, "tiles": tiles,
            "note": "Sector averages across the configured universe, delayed data."}
