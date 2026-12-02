"""
app/backtest/strategies.py
==========================
Backtest strategies. Each sees only a rolling prefix of candles (enforced by
the engine) and returns a Signal -- so no look-ahead is possible.

TASignalStrategy reuses the production TechnicalAnalysisEngine, so the
backtest measures the SAME logic the live /analyze and /debate endpoints use.
"""
from __future__ import annotations

from typing import List

from app.analysis.technical.engine import TechnicalAnalysisEngine
from app.backtest.engine import Signal
from app.connectors.base import Candle, CandleSeries


class TASignalStrategy:
    """
    Enter long when the production TA engine emits BUY with a score above a
    threshold. Stop/target are ATR-based (same shape as the live pipeline).
    """

    name = "ta_signal"

    def __init__(self, min_score: float = 0.25,
                 atr_stop_mult: float = 1.5, atr_target_mult: float = 2.25) -> None:
        self.min_score = min_score
        self.atr_stop_mult = atr_stop_mult
        self.atr_target_mult = atr_target_mult
        self._engine = TechnicalAnalysisEngine()

    @classmethod
    def from_optimized(cls) -> "TASignalStrategy":
        """
        Build a strategy using the parameters the Time Machine learned and
        persisted (optimized_params.json). This closes the self-learning loop:
        weekend optimization -> live decisions. Falls back to defaults if no
        optimization has run yet.
        """
        from app.market.optimizer import load_params
        p = load_params()
        return cls(min_score=p.min_score, atr_stop_mult=p.atr_stop,
                   atr_target_mult=p.atr_target)

    def decide(self, history: List[Candle]) -> Signal:
        if len(history) < 30:
            return Signal(enter_long=False, reason="warmup")
        series = CandleSeries(symbol="bt", interval="bt",
                              candles=history, source="backtest")
        ta = self._engine.analyse(series)
        if not ta.ok or ta.signal != "BUY" or ta.score < self.min_score:
            return Signal(enter_long=False, reason=f"no_entry ({ta.signal})")
        last = ta.last_price
        atr = ta.atr if ta.atr and ta.atr > 0 else last * 0.01
        return Signal(
            enter_long=True,
            stop=round(last - self.atr_stop_mult * atr, 4),
            target=round(last + self.atr_target_mult * atr, 4),
            reason=f"BUY score {ta.score:.2f}")


class BuyAndHoldStrategy:
    """Baseline: enter once at the first opportunity, exit on time. For comparison."""

    name = "buy_and_hold"

    def __init__(self) -> None:
        self._entered = False

    def decide(self, history: List[Candle]) -> Signal:
        if self._entered or len(history) < 30:
            return Signal(enter_long=False)
        self._entered = True
        last = history[-1].close
        return Signal(enter_long=True, stop=last * 0.5, target=last * 2.0,
                      reason="buy_and_hold")
