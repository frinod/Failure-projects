"""Tests for the stock universe module."""
from __future__ import annotations

import pytest

from app.universe.models import (
    CapTier, Exchange, LiquidityTier, ListingStatus,
    StockInfo, TradabilityStatus,
)
from app.universe.loader import (
    _classify_cap, _classify_liquidity, _classify_tradability,
    _guess_sector, UniverseRegistry,
)
from app.universe.scanner import ScanFilter, _quick_score


# ── Classification tests ──────────────────────────────────────────────────────

def test_classify_cap_large():
    assert _classify_cap(25_000, 500) == CapTier.LARGE

def test_classify_cap_mid():
    assert _classify_cap(10_000, 200) == CapTier.MID

def test_classify_cap_small():
    assert _classify_cap(1_000, 50) == CapTier.SMALL

def test_classify_cap_micro():
    assert _classify_cap(200, 20) == CapTier.MICRO

def test_classify_cap_nano():
    assert _classify_cap(50, 15) == CapTier.NANO

def test_classify_cap_penny_by_price():
    assert _classify_cap(0, 5) == CapTier.PENNY

def test_classify_cap_penny_by_cap():
    assert _classify_cap(5, 2) == CapTier.PENNY

def test_classify_cap_unknown():
    assert _classify_cap(0, 0) == CapTier.UNKNOWN

def test_classify_liquidity_high():
    assert _classify_liquidity(15) == LiquidityTier.HIGH

def test_classify_liquidity_medium():
    assert _classify_liquidity(5) == LiquidityTier.MEDIUM

def test_classify_liquidity_low():
    assert _classify_liquidity(0.5) == LiquidityTier.LOW

def test_classify_liquidity_illiquid():
    assert _classify_liquidity(0.01) == LiquidityTier.ILLIQUID


# ── Tradability tests ─────────────────────────────────────────────────────────

def _make_stock(**kwargs) -> StockInfo:
    defaults = dict(
        symbol="TEST", last_price=100.0, avg_volume=50_000,
        avg_daily_turnover_cr=5.0, liquidity=LiquidityTier.MEDIUM,
        listing_status=ListingStatus.ACTIVE,
    )
    defaults.update(kwargs)
    return StockInfo(**defaults)

def test_tradability_tradeable():
    s = _make_stock()
    assert _classify_tradability(s) == TradabilityStatus.TRADEABLE

def test_tradability_no_price():
    s = _make_stock(last_price=0.0)
    assert _classify_tradability(s) == TradabilityStatus.WATCHLIST_ONLY

def test_tradability_price_too_low():
    s = _make_stock(last_price=0.3)
    assert _classify_tradability(s) == TradabilityStatus.NOT_TRADEABLE

def test_tradability_low_volume():
    s = _make_stock(avg_volume=1000)
    assert _classify_tradability(s) == TradabilityStatus.WATCHLIST_ONLY

def test_tradability_suspended():
    s = _make_stock(listing_status=ListingStatus.SUSPENDED)
    assert _classify_tradability(s) == TradabilityStatus.NOT_TRADEABLE

def test_tradability_illiquid():
    s = _make_stock(liquidity=LiquidityTier.ILLIQUID)
    assert _classify_tradability(s) == TradabilityStatus.WATCHLIST_ONLY


# ── Sector guess ──────────────────────────────────────────────────────────────

def test_guess_sector_bank():
    assert _guess_sector("HDFC BANK LTD") == "Banking"

def test_guess_sector_pharma():
    assert _guess_sector("SUN PHARMA INDUSTRIES") == "Pharmaceuticals"

def test_guess_sector_it():
    assert _guess_sector("INFOSYS LIMITED") == "Information Technology"

def test_guess_sector_fallback():
    assert _guess_sector("RANDOM COMPANY XYZ") == "Diversified"


# ── Quick score tests ─────────────────────────────────────────────────────────

def test_quick_score_bullish():
    s = _make_stock(day_change_pct=6.0)
    s = _quick_score(s)
    assert s.scan_signal == "BUY"
    assert "strong_momentum_up" in s.scan_tags

def test_quick_score_bearish():
    s = _make_stock(day_change_pct=-6.0)
    s = _quick_score(s)
    assert s.scan_signal == "SELL"
    assert "strong_momentum_down" in s.scan_tags

def test_quick_score_hold():
    s = _make_stock(day_change_pct=0.5)
    s = _quick_score(s)
    assert s.scan_signal == "HOLD"

def test_quick_score_penny_tag():
    s = _make_stock(cap_tier=CapTier.PENNY, day_change_pct=0.0)
    s = _quick_score(s)
    assert "penny_stock" in s.scan_tags

def test_quick_score_opportunity_score_range():
    s = _make_stock(day_change_pct=5.0, liquidity=LiquidityTier.HIGH)
    s = _quick_score(s)
    assert 0.0 <= s.opportunity_score <= 1.0


# ── ScanFilter tests ──────────────────────────────────────────────────────────

def test_filter_exchange_nse():
    f = ScanFilter(exchange="NSE")
    s = _make_stock(exchange=Exchange.NSE)
    assert f.matches(s)

def test_filter_exchange_bse_excludes_nse():
    f = ScanFilter(exchange="BSE")
    s = _make_stock(exchange=Exchange.NSE)
    assert not f.matches(s)

def test_filter_min_price():
    f = ScanFilter(min_price=50.0)
    assert f.matches(_make_stock(last_price=100.0))
    assert not f.matches(_make_stock(last_price=30.0))

def test_filter_max_price():
    f = ScanFilter(max_price=200.0)
    assert f.matches(_make_stock(last_price=100.0))
    assert not f.matches(_make_stock(last_price=300.0))

def test_filter_signal():
    f = ScanFilter(signal="BUY")
    s = _make_stock()
    s.scan_signal = "BUY"
    assert f.matches(s)
    s.scan_signal = "SELL"
    assert not f.matches(s)

def test_filter_tradeable_only():
    f = ScanFilter(tradeable_only=True)
    s = _make_stock()
    s.tradability = TradabilityStatus.TRADEABLE
    assert f.matches(s)
    s.tradability = TradabilityStatus.WATCHLIST_ONLY
    assert not f.matches(s)

def test_filter_tags():
    f = ScanFilter(tags=["breakout"])
    s = _make_stock()
    s.scan_tags = ["breakout", "momentum_up"]
    assert f.matches(s)
    s.scan_tags = ["momentum_up"]
    assert not f.matches(s)

def test_filter_cap_tier():
    f = ScanFilter(cap_tiers=["large_cap"])
    s = _make_stock(cap_tier=CapTier.LARGE)
    assert f.matches(s)
    s2 = _make_stock(cap_tier=CapTier.SMALL)
    assert not f.matches(s2)

def test_filter_change_pct():
    f = ScanFilter(min_change_pct=2.0, max_change_pct=10.0)
    assert f.matches(_make_stock(day_change_pct=5.0))
    assert not f.matches(_make_stock(day_change_pct=1.0))
    assert not f.matches(_make_stock(day_change_pct=15.0))


# ── Registry tests ────────────────────────────────────────────────────────────

def test_registry_update_and_get():
    reg = UniverseRegistry()
    s = _make_stock(symbol="TESTCO")
    reg._stocks["TESTCO"] = s
    assert reg.get("TESTCO") is s
    assert reg.get("MISSING") is None

def test_registry_stats_counts():
    reg = UniverseRegistry()
    reg._stocks = {
        "A": _make_stock(symbol="A", exchange=Exchange.NSE, cap_tier=CapTier.LARGE),
        "B": _make_stock(symbol="B", exchange=Exchange.BSE, cap_tier=CapTier.SMALL),
        "C": _make_stock(symbol="C", exchange=Exchange.BOTH, cap_tier=CapTier.PENNY),
    }
    stats = reg.stats()
    assert stats.total == 3
    assert stats.nse_count == 2   # NSE + BOTH
    assert stats.bse_count == 2   # BSE + BOTH
    assert stats.both_exchanges == 1
    assert stats.large_cap == 1
    assert stats.small_cap == 1
    assert stats.penny == 1

def test_registry_tradeable_symbols():
    reg = UniverseRegistry()
    s1 = _make_stock(symbol="GOOD")
    s1.tradability = TradabilityStatus.TRADEABLE
    s2 = _make_stock(symbol="BAD")
    s2.tradability = TradabilityStatus.WATCHLIST_ONLY
    reg._stocks = {"GOOD": s1, "BAD": s2}
    assert reg.tradeable_symbols() == ["GOOD"]
