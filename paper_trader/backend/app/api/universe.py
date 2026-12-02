"""
app/api/universe.py
====================
Stock universe and scanner API routes.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel

router = APIRouter(prefix="/universe", tags=["universe"])


# ── Universe endpoints ────────────────────────────────────────────────────────

@router.get("/stats")
async def universe_stats():
    """Aggregate counts for the universe dashboard."""
    from app.universe.loader import get_registry
    reg = get_registry()
    await reg.ensure_loaded()
    return reg.stats().to_dict()


@router.get("/stocks")
async def universe_stocks(
    exchange: Optional[str] = None,
    cap_tier: Optional[str] = None,
    sector: Optional[str] = None,
    tradeable_only: bool = False,
    limit: int = Query(200, le=2000),
    offset: int = 0,
):
    """
    List stocks from the universe with optional filters.
    Returns paginated results sorted by market cap (desc).
    """
    from app.universe.loader import get_registry
    from app.universe.models import Exchange, CapTier, TradabilityStatus
    reg = get_registry()
    await reg.ensure_loaded()
    stocks = reg.all()

    if exchange and exchange.upper() != "ALL":
        ex = exchange.upper()
        stocks = [s for s in stocks if s.exchange.value in (ex, "BOTH")]
    if cap_tier:
        stocks = [s for s in stocks if s.cap_tier.value == cap_tier]
    if sector:
        stocks = [s for s in stocks if sector.lower() in s.sector.lower()]
    if tradeable_only:
        stocks = [s for s in stocks if s.tradability == TradabilityStatus.TRADEABLE]

    stocks.sort(key=lambda s: s.market_cap_cr, reverse=True)
    total = len(stocks)
    page = stocks[offset:offset + limit]
    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "stocks": [s.to_dict() for s in page],
    }


@router.get("/stock/{symbol}")
async def universe_stock(symbol: str):
    """Full profile for one stock."""
    from app.universe.loader import get_registry
    reg = get_registry()
    await reg.ensure_loaded()
    stock = reg.get(symbol.upper())
    if stock is None:
        return {"error": "not_found", "symbol": symbol}
    return stock.to_dict()


@router.post("/rebuild")
async def universe_rebuild():
    """Force a fresh rebuild of the universe from exchange sources."""
    from app.universe.loader import get_registry
    count = await get_registry().rebuild()
    return {"rebuilt": True, "total_stocks": count}


@router.post("/enrich")
async def universe_enrich(max_stocks: int = Query(100, le=500)):
    """
    Enrich up to max_stocks with live prices, market cap, and volume.
    Runs in async batches. Use sparingly during market hours.
    """
    from app.universe.enricher import enrich_batch
    from app.universe.loader import get_registry
    reg = get_registry()
    await reg.ensure_loaded()
    stocks = reg.all()
    enriched = await enrich_batch(stocks, max_stocks=max_stocks)
    for s in enriched:
        reg.update(s)
    return {"enriched": len(enriched)}


@router.get("/sectors")
async def universe_sectors():
    """List all sectors with stock counts."""
    from app.universe.loader import get_registry
    from collections import Counter
    reg = get_registry()
    await reg.ensure_loaded()
    counts = Counter(s.sector for s in reg.all())
    return {"sectors": [{"sector": k, "count": v}
                        for k, v in sorted(counts.items(), key=lambda x: -x[1])]}


# ── Scanner endpoints ─────────────────────────────────────────────────────────

class ScanRequest(BaseModel):
    exchange: Optional[str] = None
    cap_tiers: List[str] = []
    min_price: float = 0.0
    max_price: float = 0.0
    min_avg_volume: float = 0.0
    min_turnover_cr: float = 0.0
    min_rsi: float = 0.0
    max_rsi: float = 100.0
    signal: Optional[str] = None
    tags: List[str] = []
    tradeable_only: bool = False
    sector: Optional[str] = None
    min_volatility: float = 0.0
    max_volatility: float = 0.0
    min_change_pct: float = -100.0
    max_change_pct: float = 100.0
    limit: int = 100
    deep: bool = False          # True = deep TA scan (slower, more accurate)
    deep_top_n: int = 50        # how many top stocks get deep TA


@router.post("/scan")
async def universe_scan(req: ScanRequest):
    """
    Scan the full stock universe with filters.
    deep=False (default): instant, uses cached data only.
    deep=True: fetches candles for top candidates (slower, more accurate).
    """
    from app.universe.scanner import ScanFilter, get_scanner
    filt = ScanFilter.from_dict(req.model_dump())
    scanner = get_scanner()
    if req.deep:
        result = await scanner.scan(filt, deep_top_n=req.deep_top_n)
    else:
        result = await scanner.quick_scan(filt)
    return result.to_dict()


@router.get("/scan/quick")
async def universe_quick_scan(
    signal: Optional[str] = None,
    cap_tier: Optional[str] = None,
    exchange: Optional[str] = None,
    tradeable_only: bool = False,
    limit: int = Query(50, le=500),
):
    """Quick GET scan — no request body needed."""
    from app.universe.scanner import ScanFilter, get_scanner
    filt = ScanFilter()
    filt.signal = signal
    if cap_tier:
        filt.cap_tiers = [cap_tier]
    filt.exchange = exchange
    filt.tradeable_only = tradeable_only
    filt.limit = limit
    result = await get_scanner().quick_scan(filt)
    return result.to_dict()


@router.get("/scan/bullish")
async def scan_bullish(limit: int = Query(20, le=200)):
    """Top bullish opportunities across the universe."""
    from app.universe.scanner import ScanFilter, get_scanner
    filt = ScanFilter(signal="BUY", limit=limit)
    return (await get_scanner().quick_scan(filt)).to_dict()


@router.get("/scan/bearish")
async def scan_bearish(limit: int = Query(20, le=200)):
    """Top bearish opportunities across the universe."""
    from app.universe.scanner import ScanFilter, get_scanner
    filt = ScanFilter(signal="SELL", limit=limit)
    return (await get_scanner().quick_scan(filt)).to_dict()


@router.get("/scan/unusual-volume")
async def scan_unusual_volume(limit: int = Query(20, le=200)):
    """Stocks with unusual volume activity."""
    from app.universe.scanner import ScanFilter, get_scanner
    filt = ScanFilter(tags=["unusual_volume"], limit=limit)
    return (await get_scanner().quick_scan(filt)).to_dict()


@router.get("/scan/breakouts")
async def scan_breakouts(limit: int = Query(20, le=200)):
    """Stocks showing breakout signals."""
    from app.universe.scanner import ScanFilter, get_scanner
    filt = ScanFilter(tags=["breakout"], limit=limit)
    return (await get_scanner().quick_scan(filt)).to_dict()
