"""
Phase 3 — Dataset Availability
================================
Structured status codes and result types for market data availability.
Replaces bare {"error": "..."} strings so callers can branch on specific
failure modes rather than parsing error message strings.

DatasetStatus codes:
  OK                    — data available and meets quality threshold
  INSTRUMENT_NOT_FOUND  — symbol not in instrument master (permanent)
  PROVIDER_UNAVAILABLE  — circuit breaker / not logged in (transient)
  NO_DATA_FROM_PROVIDER — provider returned empty candles (may be illiquid)
  INSUFFICIENT_HISTORY  — candles exist but below caller's minimum
  DATA_QUALITY_REJECTED — quality score too low after validation
  ALL_PROVIDERS_EXHAUSTED — every configured provider tried and failed
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Any


class DatasetStatus(str, Enum):
    OK                      = "ok"
    INSTRUMENT_NOT_FOUND    = "instrument_not_found"
    PROVIDER_UNAVAILABLE    = "provider_unavailable"
    NO_DATA_FROM_PROVIDER   = "no_data_from_provider"
    INSUFFICIENT_HISTORY    = "insufficient_history"
    DATA_QUALITY_REJECTED   = "data_quality_rejected"
    ALL_PROVIDERS_EXHAUSTED = "all_providers_exhausted"


@dataclass
class DatasetResult:
    """Result for a single (symbol, interval, days) dataset request."""
    candles:         List[Dict]           # empty list when unavailable
    status:          DatasetStatus
    source:          str                  # "angel_one", "yahoo_finance", "none"
    candle_count:    int
    quality_score:   int                  # 0-100; 0 when unavailable
    warnings:        List[str] = field(default_factory=list)
    fallback_used:   bool = False         # True when secondary provider served this
    fallback_reason: Optional[str] = None # why primary was skipped

    @property
    def ok(self) -> bool:
        return self.status == DatasetStatus.OK

    def to_summary(self) -> Dict[str, Any]:
        return {
            "status":         self.status.value,
            "source":         self.source,
            "candle_count":   self.candle_count,
            "quality_score":  self.quality_score,
            "fallback_used":  self.fallback_used,
            "fallback_reason": self.fallback_reason,
            "warnings":       self.warnings,
        }


@dataclass
class MarketSnapshot:
    """
    Complete market data snapshot for one symbol, built once per request.

    All analysis functions (forecast, MTF, regime, TA) read from this
    snapshot instead of each fetching independently. This eliminates
    structural duplicate fetches.

    Dataset naming convention: candles_{interval}_{days}d
      - 15m_5d   : 15-minute candles, 5 days  — orchestrator TA path
      - 5m_10d   : 5-minute candles, 10 days  — forecast model
      - 60m_5d   : 60-minute candles, 5 days  — MTF 1h
      - 60m_30d  : 60-minute candles, 30 days — MTF 4h
      - 1d_180d  : daily candles, 180 days    — MTF 1d + regime

    Live quote is fetched independently and is never blocked by candle
    availability — a stock can have a quote even with zero candle history.
    """
    symbol:              str
    generated_at:        float            # time.time()
    instrument_found:    bool
    instrument_exchange: Optional[str]    # "NSE", "BSE", None

    # Live quote — independent of candle history
    quote:               Optional[Dict]
    quote_source:        str
    quote_fresh:         bool

    # Candle datasets
    candles_15m_5d:   DatasetResult
    candles_5m_10d:   DatasetResult
    candles_60m_5d:   DatasetResult
    candles_60m_30d:  DatasetResult
    candles_1d_180d:  DatasetResult

    def dataset_summary(self) -> Dict[str, Any]:
        return {
            "15m_5d":  self.candles_15m_5d.to_summary(),
            "5m_10d":  self.candles_5m_10d.to_summary(),
            "60m_5d":  self.candles_60m_5d.to_summary(),
            "60m_30d": self.candles_60m_30d.to_summary(),
            "1d_180d": self.candles_1d_180d.to_summary(),
        }


def _unavailable(reason: DatasetStatus) -> DatasetResult:
    """Convenience: build an empty DatasetResult for a failed dataset."""
    return DatasetResult(
        candles=[],
        status=reason,
        source="none",
        candle_count=0,
        quality_score=0,
    )
