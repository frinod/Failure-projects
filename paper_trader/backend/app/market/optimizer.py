"""
app/market/optimizer.py
=======================
The "Time Machine" offline optimizer (Phase 2 glue).

When the market is closed, this runs the backtest parameter sweep over the
configured universe (multi-year historical OHLCV, replayed bar-by-bar with no
look-ahead by the existing BacktestEngine), picks the most consistent config,
and persists it to a JSON params store that the live strategy reads on the
next open.

Reuses the already-built + tested engine (app/backtest). This module is the
"replay simulator + parameter optimization" the spec describes; the heavy
lifting already exists.

Honesty note
------------
  The optimizer reports the chosen config's cross-symbol metrics. As the
  earlier sweep showed, a positive edge is not guaranteed -- the Time Machine
  will faithfully report "best available" even when that is still unprofitable,
  rather than pretend an edge exists.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.backtest.sweep import ConfigResult, run_sweep
from app.core.config import get_settings

_PARAMS_PATH = Path(__file__).resolve().parents[2] / "data" / "optimized_params.json"


@dataclass
class OptimizedParams:
    min_score: float = 0.25
    max_hold_bars: int = 20
    atr_stop: float = 1.5
    atr_target: float = 2.25
    optimised_at: float = 0.0
    sample_symbols: int = 0
    mean_return_pct: float = 0.0
    mean_win_rate_pct: float = 0.0
    pct_profitable_symbols: float = 0.0
    mean_profit_factor: Optional[float] = None
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def load_params() -> OptimizedParams:
    """Read the persisted optimized params (SQLite, JSON fallback), or defaults."""
    try:
        from app.core.db import kv_get
        data = kv_get("optimized_params", None)
        if data:
            return OptimizedParams(**{k: v for k, v in data.items()
                                      if k in OptimizedParams.__dataclass_fields__})
    except Exception:
        pass
    try:
        if _PARAMS_PATH.exists():
            data = json.loads(_PARAMS_PATH.read_text(encoding="utf-8"))
            return OptimizedParams(**{k: v for k, v in data.items()
                                      if k in OptimizedParams.__dataclass_fields__})
    except Exception:
        pass
    return OptimizedParams(note="defaults (no optimization run yet)")


def save_params(params: OptimizedParams) -> None:
    try:
        from app.core.db import kv_set
        if kv_set("optimized_params", params.to_dict()):
            return
    except Exception:
        pass
    _PARAMS_PATH.parent.mkdir(parents=True, exist_ok=True)
    _PARAMS_PATH.write_text(json.dumps(params.to_dict(), indent=2), encoding="utf-8")


class TimeMachine:
    """Offline optimizer: sweep the universe, pick best config, persist it."""

    def __init__(self, symbols: Optional[List[str]] = None) -> None:
        self.settings = get_settings()
        self.symbols = symbols or self.settings.universe

    async def optimize(
        self,
        min_scores: Optional[List[float]] = None,
        max_holds: Optional[List[int]] = None,
        atr_stops: Optional[List[float]] = None,
        atr_targets: Optional[List[float]] = None,
        lookback: str = "2y",
    ) -> OptimizedParams:
        """Run the sweep and persist the most consistent config. Never raises."""
        try:
            results = await run_sweep(
                symbols=self.symbols,
                min_scores=min_scores or [0.25, 0.4],
                max_holds=max_holds or [10, 20, 40],
                atr_stops=atr_stops or [1.5],
                atr_targets=atr_targets or [2.25, 3.0],
                lookback=lookback,
            )
        except Exception as exc:  # noqa: BLE001
            params = load_params()
            params.note = f"optimization failed, kept previous: {exc}"
            return params

        if not results:
            return load_params()

        best: ConfigResult = results[0]  # already ranked by consistency
        s = best.summary()
        p = best.params
        params = OptimizedParams(
            min_score=p["min_score"], max_hold_bars=p["max_hold_bars"],
            atr_stop=p["atr_stop"], atr_target=p["atr_target"],
            optimised_at=time.time(), sample_symbols=s["symbols_traded"],
            mean_return_pct=s["mean_return_pct"],
            mean_win_rate_pct=s["mean_win_rate_pct"],
            pct_profitable_symbols=s["pct_profitable_symbols"],
            mean_profit_factor=s["mean_profit_factor"],
            note=("best config by cross-symbol consistency; "
                  + ("shows positive edge" if s["mean_return_pct"] > 0
                     else "NO positive edge found -- best of a losing set")),
        )
        save_params(params)
        return params


_tm: Optional[TimeMachine] = None


def get_time_machine() -> TimeMachine:
    global _tm
    if _tm is None:
        _tm = TimeMachine()
    return _tm
