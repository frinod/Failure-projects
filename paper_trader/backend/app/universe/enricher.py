"""
app/universe/enricher.py
========================
Enriches StockInfo records with live market data (price, market cap,
volume, volatility) and re-classifies cap tier, liquidity, and tradability.

Uses the DataService connector chain (Angel → Yahoo fallback) so it works
with or without Angel One credentials. Runs in batches with rate-limit
awareness to avoid hammering the API.

Called by the scanner before scoring, and by the /universe/enrich endpoint.
"""
from __future__ import annotations

import asyncio
import logging
import statistics
import time
from typing import List

from app.universe.models import StockInfo, TradabilityStatus
from app.universe.loader import (
    _classify_cap, _classify_liquidity, _classify_tradability,
)

logger = logging.getLogger(__name__)

_BATCH_SIZE = 20          # symbols per concurrent batch
_BATCH_SLEEP_S = 0.5      # pause between batches (rate-limit courtesy)


async def enrich_stock(stock: StockInfo, fast: bool = False) -> StockInfo:
    """
    Fetch live quote + recent candles for one stock and update its fields.
    Never raises — on any error the stock keeps its existing values.
    fast=True skips the slow yfinance market-cap lookup (cap tier stays as
    derived from price only), making bounded batch enrichment much quicker.
    """
    from app.connectors.registry import get_data_service
    ds = get_data_service()
    try:
        quote = await ds.get_quote(stock.symbol)
        if quote.ok:
            stock.last_price = quote.price
            stock.day_change_pct = quote.change_pct
            if quote.volume > 0:
                stock.avg_volume = quote.volume
    except Exception as exc:
        logger.debug("[enricher] quote failed for %s: %s", stock.symbol, exc)

    # Market cap from yfinance .info (slow; skipped in fast mode)
    if not fast and stock.market_cap_cr <= 0 and stock.last_price > 0:
        try:
            import yfinance as yf
            suffix = ".NS" if stock.exchange.value in ("NSE", "BOTH") else ".BO"
            info = await asyncio.to_thread(
                lambda: yf.Ticker(f"{stock.symbol}{suffix}").fast_info)
            mc = float(info.get("marketCap") or 0)
            if mc > 0:
                stock.market_cap_cr = round(mc / 1e7, 2)  # rupees -> crores
        except Exception:
            pass

    # Volatility from recent daily closes
    if stock.last_price > 0:
        try:
            from app.connectors.registry import get_data_service
            series = await get_data_service().get_candles(
                stock.symbol, interval="1d", lookback="1mo")
            if series.ok and len(series.closes) >= 5:
                closes = series.closes
                returns = [(closes[i] - closes[i-1]) / closes[i-1]
                           for i in range(1, len(closes)) if closes[i-1] > 0]
                if len(returns) >= 3:
                    stock.volatility_pct = round(statistics.stdev(returns) * 100, 2)
                # Avg volume
                vols = series.volumes
                if vols:
                    stock.avg_volume = round(sum(vols) / len(vols), 0)
                    stock.avg_daily_turnover_cr = round(
                        stock.avg_volume * stock.last_price / 1e7, 4)
        except Exception:
            pass

    # Re-classify
    stock.cap_tier = _classify_cap(stock.market_cap_cr, stock.last_price)
    stock.liquidity = _classify_liquidity(stock.avg_daily_turnover_cr)
    stock.tradability = _classify_tradability(stock)
    return stock


async def enrich_batch(stocks: List[StockInfo],
                       max_stocks: int = 200, fast: bool = False) -> List[StockInfo]:
    """
    Enrich up to max_stocks from the list in concurrent batches.
    Prioritises stocks that already have a price (faster enrichment).
    fast=True skips the slow per-stock yfinance market-cap lookup.
    """
    # Prioritise sensible candidates for a bounded enrich: real NSE equities
    # with clean alphabetic symbols (skip bond/SME junk like "001HCCL29",
    # "$08BPB"), configured-universe names first, then already-priced, then the
    # rest. This stops a bounded batch from being wasted on delisted/odd tickers.
    from app.core.config import get_settings
    pref = set(get_settings().universe)

    def _rank(s: StockInfo):
        clean = s.symbol.isalpha()
        return (
            s.symbol not in pref,          # configured universe first
            not clean,                     # clean alphabetic symbols next
            s.exchange.value == "BSE",     # NSE/BOTH before BSE-only
            s.listing_status.value == "sme",
            s.last_price <= 0,             # already-priced refreshed sooner
            s.symbol,
        )
    ordered = sorted(stocks, key=_rank)
    subset = ordered[:max_stocks]

    enriched: List[StockInfo] = []
    for i in range(0, len(subset), _BATCH_SIZE):
        batch = subset[i:i + _BATCH_SIZE]
        results = await asyncio.gather(*[enrich_stock(s, fast=fast) for s in batch],
                                       return_exceptions=True)
        for r in results:
            if isinstance(r, StockInfo):
                enriched.append(r)
            elif isinstance(r, Exception):
                logger.debug("[enricher] batch error: %s", r)
        if i + _BATCH_SIZE < len(subset):
            await asyncio.sleep(_BATCH_SLEEP_S)

    return enriched
