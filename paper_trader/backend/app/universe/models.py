"""
app/universe/models.py
======================
Data models for the complete Indian stock universe.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class Exchange(str, Enum):
    NSE = "NSE"
    BSE = "BSE"
    BOTH = "BOTH"


class CapTier(str, Enum):
    LARGE = "large_cap"       # market cap > ₹20,000 Cr
    MID = "mid_cap"           # ₹5,000–20,000 Cr
    SMALL = "small_cap"       # ₹500–5,000 Cr
    MICRO = "micro_cap"       # ₹100–500 Cr
    NANO = "nano_cap"         # ₹10–100 Cr
    PENNY = "penny"           # price < ₹10 OR market cap < ₹10 Cr
    UNKNOWN = "unknown"


class LiquidityTier(str, Enum):
    HIGH = "high"             # avg daily turnover > ₹10 Cr
    MEDIUM = "medium"         # ₹1–10 Cr
    LOW = "low"               # ₹10L–1 Cr
    ILLIQUID = "illiquid"     # < ₹10L
    UNKNOWN = "unknown"


class TradabilityStatus(str, Enum):
    TRADEABLE = "tradeable"           # meets all liquidity/volume/price checks
    WATCHLIST_ONLY = "watchlist_only" # interesting but below liquidity threshold
    NOT_TRADEABLE = "not_tradeable"   # suspended, circuit-locked, no data
    SUSPENDED = "suspended"


class ListingStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELISTED = "delisted"
    SME = "sme"


@dataclass
class StockInfo:
    """Complete profile of one listed stock."""
    symbol: str                          # canonical trading symbol (NSE preferred)
    nse_symbol: Optional[str] = None
    bse_symbol: Optional[str] = None
    bse_code: Optional[str] = None       # BSE scrip code (6-digit)
    isin: Optional[str] = None
    company_name: str = ""
    exchange: Exchange = Exchange.NSE
    sector: str = "Unknown"
    industry: str = "Unknown"
    cap_tier: CapTier = CapTier.UNKNOWN
    listing_status: ListingStatus = ListingStatus.ACTIVE
    tradability: TradabilityStatus = TradabilityStatus.WATCHLIST_ONLY

    # Live / cached market data
    last_price: float = 0.0
    market_cap_cr: float = 0.0          # crores INR
    avg_volume: float = 0.0
    avg_daily_turnover_cr: float = 0.0
    liquidity: LiquidityTier = LiquidityTier.UNKNOWN
    volatility_pct: float = 0.0         # 30-day historical volatility %
    day_change_pct: float = 0.0

    # Angel One instrument token (for live data)
    angel_token: Optional[str] = None
    angel_exchange: Optional[str] = None
    angel_trading_symbol: Optional[str] = None

    # Scan result (populated by scanner)
    scan_signal: str = "HOLD"           # BUY / SELL / HOLD
    scan_score: float = 0.0
    scan_tags: List[str] = field(default_factory=list)  # breakout, unusual_volume, etc.
    opportunity_score: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "nse_symbol": self.nse_symbol,
            "bse_symbol": self.bse_symbol,
            "bse_code": self.bse_code,
            "isin": self.isin,
            "company_name": self.company_name,
            "exchange": self.exchange.value,
            "sector": self.sector,
            "industry": self.industry,
            "cap_tier": self.cap_tier.value,
            "listing_status": self.listing_status.value,
            "tradability": self.tradability.value,
            "last_price": round(self.last_price, 4),
            "market_cap_cr": round(self.market_cap_cr, 2),
            "avg_volume": round(self.avg_volume, 0),
            "avg_daily_turnover_cr": round(self.avg_daily_turnover_cr, 4),
            "liquidity": self.liquidity.value,
            "volatility_pct": round(self.volatility_pct, 2),
            "day_change_pct": round(self.day_change_pct, 4),
            "angel_token": self.angel_token,
            "scan_signal": self.scan_signal,
            "scan_score": round(self.scan_score, 4),
            "scan_tags": self.scan_tags,
            "opportunity_score": round(self.opportunity_score, 4),
        }


@dataclass
class UniverseStats:
    """Aggregate counts for the universe dashboard."""
    total: int = 0
    nse_count: int = 0
    bse_count: int = 0
    both_exchanges: int = 0
    large_cap: int = 0
    mid_cap: int = 0
    small_cap: int = 0
    micro_cap: int = 0
    nano_cap: int = 0
    penny: int = 0
    unknown_cap: int = 0
    tradeable: int = 0
    watchlist_only: int = 0
    not_tradeable: int = 0
    suspended: int = 0
    sme: int = 0
    bullish: int = 0
    bearish: int = 0
    last_updated: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        import time
        return {
            "total": self.total,
            "nse_count": self.nse_count,
            "bse_count": self.bse_count,
            "both_exchanges": self.both_exchanges,
            "large_cap": self.large_cap,
            "mid_cap": self.mid_cap,
            "small_cap": self.small_cap,
            "micro_cap": self.micro_cap,
            "nano_cap": self.nano_cap,
            "penny": self.penny,
            "unknown_cap": self.unknown_cap,
            "tradeable": self.tradeable,
            "watchlist_only": self.watchlist_only,
            "not_tradeable": self.not_tradeable,
            "suspended": self.suspended,
            "sme": self.sme,
            "bullish": self.bullish,
            "bearish": self.bearish,
            "last_updated": self.last_updated,
        }
