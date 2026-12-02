"""
app/analysis/quant/montecarlo.py
================================
Monte Carlo price-path simulation using Geometric Brownian Motion (GBM).

Produces probability-weighted odds for the Bull/Bear agents:
  - P(price up) / P(price down) over the horizon
  - P(hitting a target before a stop) for a proposed trade

Honesty note
------------
  GBM assumes log-normal returns and constant volatility -- a simplification.
  These are probability estimates under that model, NOT guarantees. The
  number of paths and the drift/vol estimates are returned so the validation
  agents can audit the assumptions.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class MonteCarloResult:
    symbol: str
    horizon: int                      # steps simulated
    paths: int
    prob_up: float = 0.0              # 0-100
    prob_down: float = 0.0
    prob_flat: float = 0.0
    expected_return_pct: float = 0.0
    p5_return_pct: float = 0.0        # 5th percentile (downside)
    p95_return_pct: float = 0.0       # 95th percentile (upside)
    prob_hit_target: Optional[float] = None
    prob_hit_stop: Optional[float] = None
    drift: float = 0.0
    volatility: float = 0.0
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol, "horizon": self.horizon, "paths": self.paths,
            "prob_up": round(self.prob_up, 2), "prob_down": round(self.prob_down, 2),
            "prob_flat": round(self.prob_flat, 2),
            "expected_return_pct": round(self.expected_return_pct, 4),
            "p5_return_pct": round(self.p5_return_pct, 4),
            "p95_return_pct": round(self.p95_return_pct, 4),
            "prob_hit_target": (round(self.prob_hit_target, 2)
                                if self.prob_hit_target is not None else None),
            "prob_hit_stop": (round(self.prob_hit_stop, 2)
                              if self.prob_hit_stop is not None else None),
            "drift": round(self.drift, 8), "volatility": round(self.volatility, 8),
            "error": self.error,
        }


def _log_returns(closes: List[float]) -> List[float]:
    out = []
    for i in range(1, len(closes)):
        if closes[i - 1] > 0 and closes[i] > 0:
            out.append(math.log(closes[i] / closes[i - 1]))
    return out


def simulate(
    closes: List[float],
    symbol: str = "",
    horizon: int = 30,
    paths: int = 2000,
    target: Optional[float] = None,
    stop: Optional[float] = None,
    flat_band_pct: float = 0.25,
    seed: Optional[int] = None,
) -> MonteCarloResult:
    """
    Run a GBM Monte Carlo simulation from the last close.

    horizon: number of forward steps (same cadence as the candles)
    paths:   number of simulated price paths
    target/stop: optional absolute price levels to estimate hit probabilities
    flat_band_pct: moves within +/- this percent count as "flat"
    """
    if len(closes) < 20:
        return MonteCarloResult(symbol=symbol, horizon=horizon, paths=paths,
                                error="insufficient_history")
    rets = _log_returns(closes)
    if len(rets) < 10:
        return MonteCarloResult(symbol=symbol, horizon=horizon, paths=paths,
                                error="insufficient_returns")

    mu = sum(rets) / len(rets)
    var = sum((r - mu) ** 2 for r in rets) / len(rets)
    sigma = math.sqrt(var)
    s0 = closes[-1]

    rng = random.Random(seed)
    ups = downs = flats = 0
    hit_target = hit_stop = 0
    final_returns: List[float] = []

    for _ in range(paths):
        price = s0
        path_hit_target = path_hit_stop = False
        for _ in range(horizon):
            shock = rng.gauss(0.0, 1.0)
            price *= math.exp((mu - 0.5 * var) + sigma * shock)
            if target is not None and price >= target:
                path_hit_target = True
            if stop is not None and price <= stop:
                path_hit_stop = True
        ret_pct = (price - s0) / s0 * 100
        final_returns.append(ret_pct)
        if ret_pct > flat_band_pct:
            ups += 1
        elif ret_pct < -flat_band_pct:
            downs += 1
        else:
            flats += 1
        if path_hit_target:
            hit_target += 1
        if path_hit_stop:
            hit_stop += 1

    final_returns.sort()
    n = len(final_returns)

    def pct(p: float) -> float:
        idx = min(n - 1, max(0, int(p * n)))
        return final_returns[idx]

    return MonteCarloResult(
        symbol=symbol, horizon=horizon, paths=paths,
        prob_up=ups / paths * 100, prob_down=downs / paths * 100,
        prob_flat=flats / paths * 100,
        expected_return_pct=sum(final_returns) / n,
        p5_return_pct=pct(0.05), p95_return_pct=pct(0.95),
        prob_hit_target=(hit_target / paths * 100) if target is not None else None,
        prob_hit_stop=(hit_stop / paths * 100) if stop is not None else None,
        drift=mu, volatility=sigma,
    )
