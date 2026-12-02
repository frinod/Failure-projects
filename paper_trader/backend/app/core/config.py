"""
app/core/config.py
==================
Central configuration. Values can be overridden by environment variables
prefixed with PT_ (e.g. PT_DEFAULT_EXCHANGE=NSE).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List

# Load backend/.env into the environment (if present) so connectors can read
# credentials via os.getenv. Never hardcode secrets.
try:
    from dotenv import load_dotenv
    _ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "..", "..", ".env")
    load_dotenv(os.path.normpath(_ENV_PATH), override=False)
except Exception:
    pass


def _env(name: str, default: str) -> str:
    return os.environ.get(f"PT_{name}", default)


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(f"PT_{name}", default))
    except (TypeError, ValueError):
        return default


@dataclass
class Settings:
    """Application settings. Instantiate once via get_settings()."""

    app_name: str = "Paper Trader"
    version: str = "0.1.0"

    # Data
    default_exchange: str = field(default_factory=lambda: _env("DEFAULT_EXCHANGE", "NSE"))
    quote_cache_ttl_s: float = field(default_factory=lambda: _env_float("QUOTE_CACHE_TTL_S", 5.0))
    candle_cache_ttl_s: float = field(default_factory=lambda: _env_float("CANDLE_CACHE_TTL_S", 60.0))

    # Paper trading
    starting_cash: float = field(default_factory=lambda: _env_float("STARTING_CASH", 1_000_000.0))
    commission_bps: float = field(default_factory=lambda: _env_float("COMMISSION_BPS", 3.0))  # 0.03%
    slippage_bps: float = field(default_factory=lambda: _env_float("SLIPPAGE_BPS", 2.0))      # 0.02%

    # Risk defaults used by the debate judge
    min_reward_risk: float = field(default_factory=lambda: _env_float("MIN_REWARD_RISK", 1.5))
    min_model_confidence: float = field(default_factory=lambda: _env_float("MIN_MODEL_CONFIDENCE", 55.0))

    # Market session (Phase 1). NSE/BSE regular session is 09:15-15:30 IST.
    market_timezone: str = field(default_factory=lambda: _env("MARKET_TZ", "Asia/Kolkata"))
    session_open: str = field(default_factory=lambda: _env("SESSION_OPEN", "09:15"))
    session_close: str = field(default_factory=lambda: _env("SESSION_CLOSE", "15:30"))
    pre_open_start: str = field(default_factory=lambda: _env("PRE_OPEN_START", "09:00"))

    # Time Machine universe (symbols optimised offline when market is closed).
    universe: List[str] = field(default_factory=lambda: [
        "RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK",
        "SBIN", "ITC", "LT", "AXISBANK", "HINDUNILVR",
    ])

    # Autonomy: auto-start the monitoring state machine on server boot.
    autostart_controller: bool = field(
        default_factory=lambda: _env("AUTOSTART_CONTROLLER", "1") not in ("0", "false", "False"))
    controller_poll_s: float = field(
        default_factory=lambda: _env_float("CONTROLLER_POLL_S", 60.0))

    # Bounded auto-enrich of the stock universe on boot (populates dashboard
    # counts). Enriches a batch, not all ~13k stocks, to respect rate limits.
    auto_enrich: bool = field(
        default_factory=lambda: _env("AUTO_ENRICH", "1") not in ("0", "false", "False"))
    auto_enrich_count: int = field(
        default_factory=lambda: int(_env_float("AUTO_ENRICH_COUNT", 150)))

    @property
    def default_suffix(self) -> str:
        """Yahoo ticker suffix for the default exchange."""
        return {"NSE": ".NS", "BSE": ".BO"}.get(self.default_exchange, "")


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return the singleton Settings instance."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
