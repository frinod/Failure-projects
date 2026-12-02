"""
app/universe/loader.py
======================
Builds and maintains the complete NSE + BSE stock universe.

Sources (in priority order, all free/public):
  1. Angel One scrip master (already cached at data/angel_instruments.json)
     — covers all NSE EQ + BSE EQ instruments with token, ISIN, sector.
  2. NSE equity list CSV  (https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv)
     — official NSE equity master: symbol, company name, ISIN, series.
  3. BSE equity list CSV  (https://api.bseindia.com/BseIndiaAPI/api/ListofScripData/w?...)
     — BSE scrip master: scrip code, name, ISIN, sector, status.
  4. yfinance .info fallback for market cap / sector when not in master.

All sources degrade gracefully. The universe is rebuilt daily (TTL 24h) and
persisted to data/universe.json so restarts are instant.

Classification rules (deterministic, auditable):
  CapTier:      based on market_cap_cr thresholds OR price < ₹10 -> PENNY
  LiquidityTier: based on avg_daily_turnover_cr
  Tradability:  TRADEABLE if price > 0.5, avg_volume > 5000, not suspended
                WATCHLIST_ONLY if price > 0 but below liquidity threshold
                NOT_TRADEABLE if suspended / no price / circuit-locked
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Dict, List, Optional

from app.universe.models import (
    CapTier, Exchange, LiquidityTier, ListingStatus,
    StockInfo, TradabilityStatus, UniverseStats,
)

logger = logging.getLogger(__name__)

_CACHE_PATH = Path(__file__).resolve().parents[2] / "data" / "universe.json"
_CACHE_TTL_S = 24 * 3600   # rebuild daily

# NSE equity master CSV
_NSE_CSV_URL = ("https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv")
# BSE equity list (JSON API — free, no auth)
_BSE_API_URL = ("https://api.bseindia.com/BseIndiaAPI/api/ListofScripData/w?"
                "Group=&Scripcode=&industry=&segment=Equity&status=Active")

# NSE sector mapping from Angel scrip master "name" field patterns
_SECTOR_KEYWORDS: Dict[str, str] = {
    "BANK": "Banking", "FINANCE": "Financial Services", "NBFC": "Financial Services",
    "PHARMA": "Pharmaceuticals", "DRUG": "Pharmaceuticals", "HOSPITAL": "Healthcare",
    "HEALTH": "Healthcare", "IT": "Information Technology", "TECH": "Information Technology",
    "SOFTWARE": "Information Technology", "INFOSYS": "Information Technology",
    "AUTO": "Automobile", "MOTOR": "Automobile", "TYRE": "Automobile",
    "STEEL": "Metals & Mining", "METAL": "Metals & Mining", "MINING": "Metals & Mining",
    "CEMENT": "Construction", "INFRA": "Infrastructure", "REALTY": "Real Estate",
    "POWER": "Power & Energy", "ENERGY": "Power & Energy", "OIL": "Oil & Gas",
    "GAS": "Oil & Gas", "PETRO": "Oil & Gas", "FMCG": "FMCG", "CONSUMER": "FMCG",
    "TEXTILE": "Textiles", "COTTON": "Textiles", "CHEMICAL": "Chemicals",
    "AGRO": "Agriculture", "SUGAR": "Agriculture", "MEDIA": "Media & Entertainment",
    "TELECOM": "Telecom", "AVIATION": "Aviation", "HOTEL": "Hospitality",
    "INSURANCE": "Insurance", "CAPITAL": "Capital Markets",
}


def _guess_sector(name: str) -> str:
    n = name.upper()
    for kw, sector in _SECTOR_KEYWORDS.items():
        if kw in n:
            return sector
    return "Diversified"


def _classify_cap(market_cap_cr: float, price: float) -> CapTier:
    if price > 0 and price < 10:
        return CapTier.PENNY
    if market_cap_cr <= 0:
        return CapTier.UNKNOWN
    if market_cap_cr >= 20_000:
        return CapTier.LARGE
    if market_cap_cr >= 5_000:
        return CapTier.MID
    if market_cap_cr >= 500:
        return CapTier.SMALL
    if market_cap_cr >= 100:
        return CapTier.MICRO
    if market_cap_cr >= 10:
        return CapTier.NANO
    return CapTier.PENNY


def _classify_liquidity(turnover_cr: float) -> LiquidityTier:
    if turnover_cr >= 10:
        return LiquidityTier.HIGH
    if turnover_cr >= 1:
        return LiquidityTier.MEDIUM
    if turnover_cr >= 0.1:
        return LiquidityTier.LOW
    return LiquidityTier.ILLIQUID


def _classify_tradability(stock: StockInfo) -> TradabilityStatus:
    if stock.listing_status in (ListingStatus.SUSPENDED, ListingStatus.DELISTED):
        return TradabilityStatus.NOT_TRADEABLE
    if stock.last_price <= 0:
        return TradabilityStatus.WATCHLIST_ONLY
    if stock.last_price < 0.5:
        return TradabilityStatus.NOT_TRADEABLE
    if stock.avg_volume < 5_000:
        return TradabilityStatus.WATCHLIST_ONLY
    if stock.liquidity == LiquidityTier.ILLIQUID:
        return TradabilityStatus.WATCHLIST_ONLY
    return TradabilityStatus.TRADEABLE


# ── Source fetchers ───────────────────────────────────────────────────────────

def _fetch_nse_csv() -> Dict[str, dict]:
    """Fetch NSE equity master CSV. Returns {symbol: {company, isin, series}}."""
    try:
        import httpx
        headers = {
            "User-Agent": "Mozilla/5.0",
            "Accept": "text/csv,*/*",
            "Referer": "https://www.nseindia.com/",
        }
        resp = httpx.get(_NSE_CSV_URL, headers=headers, timeout=20.0, follow_redirects=True)
        resp.raise_for_status()
        import csv, io
        reader = csv.DictReader(io.StringIO(resp.text))
        out: Dict[str, dict] = {}
        for row in reader:
            sym = (row.get("SYMBOL") or row.get("Symbol") or "").strip().upper()
            if not sym:
                continue
            out[sym] = {
                "company_name": (row.get("NAME OF COMPANY") or row.get("Company Name") or sym).strip(),
                "isin": (row.get("ISIN NUMBER") or row.get("ISIN") or "").strip(),
                "series": (row.get("SERIES") or "EQ").strip(),
            }
        logger.info("[universe] NSE CSV: %d symbols", len(out))
        return out
    except Exception as exc:
        logger.warning("[universe] NSE CSV fetch failed: %s", exc)
        return {}


def _fetch_bse_list() -> Dict[str, dict]:
    """Fetch BSE equity list. Returns {isin: {bse_code, name, sector, status}}."""
    try:
        import httpx
        headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.bseindia.com/"}
        resp = httpx.get(_BSE_API_URL, headers=headers, timeout=20.0, follow_redirects=True)
        resp.raise_for_status()
        data = resp.json()
        # BSE API returns a list under various keys
        rows = data if isinstance(data, list) else (
            data.get("Table") or data.get("data") or data.get("Data") or [])
        out: Dict[str, dict] = {}
        for row in rows:
            isin = (row.get("ISIN_NUMBER") or row.get("isin") or "").strip()
            code = str(row.get("SCRIP_CD") or row.get("scripcode") or "").strip()
            name = (row.get("SC_NAME") or row.get("scrip_name") or "").strip()
            sector = (row.get("INDUSTRY") or row.get("sector") or "").strip()
            status = (row.get("STATUS") or "Active").strip()
            if isin:
                out[isin] = {"bse_code": code, "company_name": name,
                             "sector": sector, "status": status}
        logger.info("[universe] BSE list: %d ISINs", len(out))
        return out
    except Exception as exc:
        logger.warning("[universe] BSE list fetch failed: %s", exc)
        return {}


def _load_angel_master() -> List[dict]:
    """Load the cached Angel scrip master (all exchanges)."""
    try:
        from app.connectors.angel_instruments import _CACHE_PATH as angel_cache
        if angel_cache.exists():
            raw = json.loads(angel_cache.read_text(encoding="utf-8"))
            return raw if isinstance(raw, list) else []
    except Exception as exc:
        logger.debug("[universe] angel master load failed: %s", exc)
    return []


# ── Universe builder ──────────────────────────────────────────────────────────

def build_universe() -> List[StockInfo]:
    """
    Build the complete NSE+BSE stock universe from all available sources.
    Returns a list of StockInfo objects, one per unique symbol.
    """
    logger.info("[universe] building complete stock universe...")
    t0 = time.time()

    # 1. Angel scrip master (primary — has tokens for live data)
    angel_rows = _load_angel_master()
    # Build NSE EQ index: {symbol: row}
    nse_angel: Dict[str, dict] = {}
    bse_angel: Dict[str, dict] = {}
    for row in angel_rows:
        exch = row.get("exch_seg", "")
        tsym = row.get("symbol", "")
        itype = (row.get("instrumenttype") or "").strip()
        if exch == "NSE" and tsym.endswith("-EQ"):
            sym = tsym[:-3].upper()
            nse_angel[sym] = row
        elif exch == "BSE":
            # BSE equities in the Angel master have NO "-EQ" suffix: the symbol
            # equals the name (e.g. "BAJFINANCE") and instrumenttype is empty.
            # Indices are instrumenttype "AMXIDX". Exclude indices; keep equities.
            if itype or not tsym:
                continue
            sym = tsym.upper()
            bse_angel[sym] = row

    # 2. NSE CSV (company names, ISINs)
    nse_csv = _fetch_nse_csv()

    # 3. BSE list (BSE codes, sectors)
    bse_by_isin = _fetch_bse_list()

    # Build ISIN -> BSE info lookup
    isin_to_bse: Dict[str, dict] = bse_by_isin  # already keyed by ISIN

    # Merge: start from NSE symbols (most reliable for trading)
    stocks: Dict[str, StockInfo] = {}

    # From NSE CSV (most complete NSE list)
    for sym, csv_row in nse_csv.items():
        isin = csv_row.get("isin", "")
        series = csv_row.get("series", "EQ")
        if series not in ("EQ", "BE", "BZ", "SM", "ST"):
            continue  # skip non-equity series
        angel_row = nse_angel.get(sym, {})
        bse_info = isin_to_bse.get(isin, {})
        sector = _guess_sector(csv_row.get("company_name", sym))
        if bse_info.get("sector"):
            sector = bse_info["sector"] or sector

        listing = ListingStatus.SME if series in ("SM", "ST") else ListingStatus.ACTIVE
        exch = Exchange.BOTH if bse_info else Exchange.NSE

        s = StockInfo(
            symbol=sym,
            nse_symbol=sym,
            bse_symbol=sym if bse_info else None,
            bse_code=bse_info.get("bse_code"),
            isin=isin or None,
            company_name=csv_row.get("company_name", sym),
            exchange=exch,
            sector=sector,
            listing_status=listing,
            angel_token=angel_row.get("token"),
            angel_exchange="NSE" if angel_row else None,
            angel_trading_symbol=angel_row.get("symbol"),
        )
        stocks[sym] = s

    # Add BSE-only stocks (not on NSE) from Angel BSE master
    for sym, row in bse_angel.items():
        if sym in stocks:
            # Already have it from NSE; just add BSE token info
            stocks[sym].bse_symbol = sym
            if not stocks[sym].bse_code:
                stocks[sym].bse_code = row.get("token")
            if stocks[sym].exchange == Exchange.NSE:
                stocks[sym].exchange = Exchange.BOTH
            continue
        isin = row.get("isin", "")
        bse_info = isin_to_bse.get(isin, {})
        s = StockInfo(
            symbol=sym,
            bse_symbol=sym,
            bse_code=row.get("token"),
            isin=isin or None,
            company_name=row.get("name", sym),
            exchange=Exchange.BSE,
            sector=_guess_sector(row.get("name", sym)),
            listing_status=ListingStatus.ACTIVE,
            angel_token=row.get("token"),
            angel_exchange="BSE",
            angel_trading_symbol=row.get("symbol"),
        )
        stocks[sym] = s

    result = list(stocks.values())
    elapsed = round(time.time() - t0, 2)
    logger.info("[universe] built %d stocks in %.2fs (NSE+BSE)", len(result), elapsed)
    return result


def _save_cache(stocks: List[StockInfo]) -> None:
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        data = {"built_at": time.time(), "stocks": [s.to_dict() for s in stocks]}
        _CACHE_PATH.write_text(json.dumps(data), encoding="utf-8")
    except Exception as exc:
        logger.debug("[universe] cache save failed: %s", exc)


def _load_cache() -> Optional[List[StockInfo]]:
    try:
        if not _CACHE_PATH.exists():
            return None
        data = json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
        if time.time() - data.get("built_at", 0) > _CACHE_TTL_S:
            return None
        stocks = []
        for d in data.get("stocks", []):
            s = StockInfo(
                symbol=d["symbol"],
                nse_symbol=d.get("nse_symbol"),
                bse_symbol=d.get("bse_symbol"),
                bse_code=d.get("bse_code"),
                isin=d.get("isin"),
                company_name=d.get("company_name", d["symbol"]),
                exchange=Exchange(d.get("exchange", "NSE")),
                sector=d.get("sector", "Unknown"),
                industry=d.get("industry", "Unknown"),
                cap_tier=CapTier(d.get("cap_tier", "unknown")),
                listing_status=ListingStatus(d.get("listing_status", "active")),
                tradability=TradabilityStatus(d.get("tradability", "watchlist_only")),
                last_price=d.get("last_price", 0.0),
                market_cap_cr=d.get("market_cap_cr", 0.0),
                avg_volume=d.get("avg_volume", 0.0),
                avg_daily_turnover_cr=d.get("avg_daily_turnover_cr", 0.0),
                liquidity=LiquidityTier(d.get("liquidity", "unknown")),
                volatility_pct=d.get("volatility_pct", 0.0),
                day_change_pct=d.get("day_change_pct", 0.0),
                angel_token=d.get("angel_token"),
                angel_exchange=d.get("angel_exchange"),  # type: ignore[arg-type]
                angel_trading_symbol=d.get("angel_trading_symbol"),
                scan_signal=d.get("scan_signal", "HOLD"),
                scan_score=d.get("scan_score", 0.0),
                scan_tags=d.get("scan_tags", []),
                opportunity_score=d.get("opportunity_score", 0.0),
            )
            stocks.append(s)
        logger.info("[universe] loaded %d stocks from cache", len(stocks))
        return stocks
    except Exception as exc:
        logger.debug("[universe] cache load failed: %s", exc)
        return None


# ── Universe registry (singleton) ─────────────────────────────────────────────

class UniverseRegistry:
    """
    Singleton registry of all listed stocks. Rebuilt daily; instant on restart
    from cache. Thread-safe reads; async rebuild via asyncio.to_thread.
    """

    def __init__(self) -> None:
        self._stocks: Dict[str, StockInfo] = {}
        self._built_at: float = 0.0
        self._building = False

    def _load(self) -> None:
        cached = _load_cache()
        if cached:
            self._stocks = {s.symbol: s for s in cached}
            self._built_at = time.time()
            return
        stocks = build_universe()
        _save_cache(stocks)
        self._stocks = {s.symbol: s for s in stocks}
        self._built_at = time.time()

    async def ensure_loaded(self) -> None:
        if self._stocks:
            return
        if self._building:
            # Wait for the other coroutine to finish
            while self._building:
                await asyncio.sleep(0.2)
            return
        self._building = True
        try:
            await asyncio.to_thread(self._load)
        finally:
            self._building = False

    async def rebuild(self) -> int:
        """Force a fresh rebuild (ignores cache TTL)."""
        self._building = True
        try:
            stocks = await asyncio.to_thread(build_universe)
            _save_cache(stocks)
            self._stocks = {s.symbol: s for s in stocks}
            self._built_at = time.time()
            return len(stocks)
        finally:
            self._building = False

    def all(self) -> List[StockInfo]:
        return list(self._stocks.values())

    def get(self, symbol: str) -> Optional[StockInfo]:
        return self._stocks.get(symbol.upper())

    def update(self, stock: StockInfo) -> None:
        self._stocks[stock.symbol] = stock

    def stats(self) -> UniverseStats:
        stocks = self.all()
        s = UniverseStats(last_updated=self._built_at)
        s.total = len(stocks)
        for st in stocks:
            if st.exchange == Exchange.NSE:
                s.nse_count += 1
            elif st.exchange == Exchange.BSE:
                s.bse_count += 1
            else:
                s.nse_count += 1
                s.bse_count += 1
                s.both_exchanges += 1
            cap = st.cap_tier
            if cap == CapTier.LARGE: s.large_cap += 1
            elif cap == CapTier.MID: s.mid_cap += 1
            elif cap == CapTier.SMALL: s.small_cap += 1
            elif cap == CapTier.MICRO: s.micro_cap += 1
            elif cap == CapTier.NANO: s.nano_cap += 1
            elif cap == CapTier.PENNY: s.penny += 1
            else: s.unknown_cap += 1
            t = st.tradability
            if t == TradabilityStatus.TRADEABLE: s.tradeable += 1
            elif t == TradabilityStatus.WATCHLIST_ONLY: s.watchlist_only += 1
            elif t == TradabilityStatus.NOT_TRADEABLE: s.not_tradeable += 1
            elif t == TradabilityStatus.SUSPENDED: s.suspended += 1
            if st.listing_status == ListingStatus.SME: s.sme += 1
            if st.scan_signal == "BUY": s.bullish += 1
            elif st.scan_signal == "SELL": s.bearish += 1
        return s

    def tradeable_symbols(self) -> List[str]:
        return [s.symbol for s in self.all()
                if s.tradability == TradabilityStatus.TRADEABLE]

    def is_stale(self) -> bool:
        return time.time() - self._built_at > _CACHE_TTL_S


_registry: Optional[UniverseRegistry] = None


def get_registry() -> UniverseRegistry:
    global _registry
    if _registry is None:
        _registry = UniverseRegistry()
    return _registry
