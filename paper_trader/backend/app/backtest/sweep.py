"""
app/backtest/sweep.py
=====================
Parameter sweep harness for the backtesting engine.

Runs a strategy across a list of symbols and a grid of parameters, then
aggregates results PER CONFIG across symbols. The ranking metric deliberately
rewards cross-symbol consistency (how many symbols were profitable, and the
mean profit factor) rather than a single lucky peak -- this is the main
guard against overfitting.

Honesty
-------
  A config that looks good here is still in-sample and could be curve-fit.
  The report flags the sample size and the spread across symbols so the
  result can be judged, not just trusted.
"""
from __future__ import annotations

import asyncio
import itertools
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.backtest.engine import BacktestEngine
from app.backtest.strategies import TASignalStrategy
from app.connectors.registry import get_data_service


@dataclass
class ConfigResult:
    params: Dict[str, Any]
    per_symbol: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    @property
    def symbols_with_trades(self) -> List[str]:
        return [s for s, m in self.per_symbol.items() if m.get("num_trades", 0) > 0]

    @property
    def total_trades(self) -> int:
        return sum(m.get("num_trades", 0) for m in self.per_symbol.values())

    @property
    def mean_return(self) -> float:
        vals = [m["total_return_pct"] for m in self.per_symbol.values()
                if m.get("num_trades", 0) > 0]
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    @property
    def mean_win_rate(self) -> float:
        vals = [m["win_rate_pct"] for m in self.per_symbol.values()
                if m.get("num_trades", 0) > 0]
        return round(sum(vals) / len(vals), 2) if vals else 0.0

    @property
    def pct_profitable_symbols(self) -> float:
        traded = self.symbols_with_trades
        if not traded:
            return 0.0
        profitable = sum(1 for s in traded
                         if self.per_symbol[s]["total_return_pct"] > 0)
        return round(profitable / len(traded) * 100, 1)

    @property
    def mean_profit_factor(self) -> Optional[float]:
        vals = [m["profit_factor"] for m in self.per_symbol.values()
                if m.get("num_trades", 0) > 0 and isinstance(m.get("profit_factor"), (int, float))]
        return round(sum(vals) / len(vals), 3) if vals else None

    def summary(self) -> Dict[str, Any]:
        return {
            "params": self.params,
            "symbols_traded": len(self.symbols_with_trades),
            "total_trades": self.total_trades,
            "mean_return_pct": self.mean_return,
            "mean_win_rate_pct": self.mean_win_rate,
            "pct_profitable_symbols": self.pct_profitable_symbols,
            "mean_profit_factor": self.mean_profit_factor,
        }


async def run_sweep(
    symbols: List[str],
    min_scores: List[float],
    max_holds: List[int],
    atr_stops: List[float],
    atr_targets: List[float],
    interval: str = "1d",
    lookback: str = "2y",
) -> List[ConfigResult]:
    """Run the full grid and return per-config aggregated results."""
    ds = get_data_service()

    # Fetch each symbol's candles once (reused across all configs). This is the
    # only async I/O; the backtests themselves are CPU-bound.
    series_map = {}
    for sym in symbols:
        cs = await ds.get_candles(sym, interval=interval, lookback=lookback)
        if cs.ok:
            series_map[sym] = cs

    # Offload the CPU-heavy grid to a worker thread so the event loop (and the
    # API) stays responsive while the Time Machine runs.
    return await asyncio.to_thread(
        _run_grid, series_map, min_scores, max_holds, atr_stops, atr_targets)


def _run_grid(series_map, min_scores, max_holds, atr_stops, atr_targets):
    """Synchronous grid computation. Runs in a thread via run_sweep()."""
    results: List[ConfigResult] = []
    grid = itertools.product(min_scores, max_holds, atr_stops, atr_targets)
    for min_score, max_hold, atr_stop, atr_target in grid:
        params = {"min_score": min_score, "max_hold_bars": max_hold,
                  "atr_stop": atr_stop, "atr_target": atr_target}
        cfg = ConfigResult(params=params)
        for sym, cs in series_map.items():
            engine = BacktestEngine(max_hold_bars=max_hold)
            strat = TASignalStrategy(min_score=min_score,
                                     atr_stop_mult=atr_stop,
                                     atr_target_mult=atr_target)
            res = engine.run(cs, strat)
            cfg.per_symbol[sym] = res.metrics() if not res.error else {"num_trades": 0}
        results.append(cfg)

    # Rank by cross-symbol consistency: profitable-symbol %, then mean PF,
    # then mean return. Configs with too few trades are pushed down.
    def rank_key(c: ConfigResult):
        enough = c.total_trades >= 20
        pf = c.mean_profit_factor or 0.0
        return (enough, c.pct_profitable_symbols, pf, c.mean_return)

    results.sort(key=rank_key, reverse=True)
    return results


def main():
    import json

    symbols = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK",
               "SBIN", "ITC", "LT", "AXISBANK", "HINDUNILVR"]
    results = asyncio.run(run_sweep(
        symbols=symbols,
        min_scores=[0.25, 0.4, 0.55],
        max_holds=[10, 20, 40],
        atr_stops=[1.5],
        atr_targets=[2.25, 3.0],
    ))
    print(f"Swept {len(results)} configs over {len(symbols)} symbols.\n")
    print("TOP 5 CONFIGS (by cross-symbol consistency):")
    for i, c in enumerate(results[:5], 1):
        s = c.summary()
        print(f"\n#{i} {s['params']}")
        print(f"    symbols_traded={s['symbols_traded']} total_trades={s['total_trades']}")
        print(f"    mean_return={s['mean_return_pct']}%  mean_win_rate={s['mean_win_rate_pct']}%")
        print(f"    profitable_symbols={s['pct_profitable_symbols']}%  "
              f"mean_profit_factor={s['mean_profit_factor']}")
    print("\nWORST CONFIG:")
    w = results[-1].summary()
    print(f"    {w['params']} -> mean_return={w['mean_return_pct']}% "
          f"profitable_symbols={w['pct_profitable_symbols']}%")


if __name__ == "__main__":
    main()
