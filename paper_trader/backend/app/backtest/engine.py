"""
app/backtest/engine.py
======================
Walk-forward backtesting engine with no look-ahead bias.

Replay model
------------
  For each bar i in the series, the Strategy sees ONLY candles[0..i] (a
  rolling prefix) and decides whether to open a long. This guarantees no
  look-ahead: a decision at bar i can never use data from bar i+1 onward.

  Entry fills at the NEXT bar's open (you cannot trade on the same bar whose
  close produced the signal). Stop / target / max-hold exits are checked on
  each subsequent bar using its high/low. Commission and slippage come from
  Settings, so results are realistic, not idealised.

Honesty
-------
  Backtest performance is historical and in-sample to the strategy's rules.
  It is NOT a guarantee of future results. Metrics are reported plainly with
  the assumptions (costs, bar interval, sample size) alongside.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol

from app.connectors.base import Candle, CandleSeries
from app.core.config import get_settings


# ── Strategy interface ──────────────────────────────────────────────────────

@dataclass
class Signal:
    """A strategy's decision at one bar."""
    enter_long: bool = False
    stop: Optional[float] = None       # absolute price
    target: Optional[float] = None     # absolute price
    reason: str = ""


class Strategy(Protocol):
    """A backtest strategy sees a rolling prefix of candles and decides."""

    name: str

    def decide(self, history: List[Candle]) -> Signal:
        """Return a Signal using ONLY the candles provided (no look-ahead)."""
        ...


# ── Trade + result models ───────────────────────────────────────────────────

@dataclass
class TradeRecord:
    entry_index: int
    entry_time: float
    entry_price: float
    exit_index: int = -1
    exit_time: float = 0.0
    exit_price: float = 0.0
    quantity: int = 0
    pnl: float = 0.0
    return_pct: float = 0.0
    exit_reason: str = ""          # target / stop / time / end
    commission: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entry_index": self.entry_index, "entry_time": self.entry_time,
            "entry_price": round(self.entry_price, 4),
            "exit_index": self.exit_index, "exit_time": self.exit_time,
            "exit_price": round(self.exit_price, 4), "quantity": self.quantity,
            "pnl": round(self.pnl, 2), "return_pct": round(self.return_pct, 4),
            "exit_reason": self.exit_reason, "commission": round(self.commission, 4),
        }


@dataclass
class BacktestResult:
    symbol: str
    interval: str
    bars: int
    trades: List[TradeRecord] = field(default_factory=list)
    starting_equity: float = 0.0
    ending_equity: float = 0.0
    assumptions: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None

    # ── Metrics (computed) ────────────────────────────────────────────
    @property
    def num_trades(self) -> int:
        return len(self.trades)

    @property
    def wins(self) -> List[TradeRecord]:
        return [t for t in self.trades if t.pnl > 0]

    @property
    def losses(self) -> List[TradeRecord]:
        return [t for t in self.trades if t.pnl <= 0]

    @property
    def win_rate(self) -> float:
        return round(len(self.wins) / self.num_trades * 100, 2) if self.num_trades else 0.0

    @property
    def total_return_pct(self) -> float:
        if self.starting_equity <= 0:
            return 0.0
        return round((self.ending_equity - self.starting_equity)
                     / self.starting_equity * 100, 4)

    @property
    def profit_factor(self) -> Optional[float]:
        gross_win = sum(t.pnl for t in self.wins)
        gross_loss = abs(sum(t.pnl for t in self.losses))
        if gross_loss == 0:
            return None if gross_win == 0 else float("inf")
        return round(gross_win / gross_loss, 3)

    @property
    def avg_win_pct(self) -> float:
        return round(sum(t.return_pct for t in self.wins) / len(self.wins), 4) if self.wins else 0.0

    @property
    def avg_loss_pct(self) -> float:
        return round(sum(t.return_pct for t in self.losses) / len(self.losses), 4) if self.losses else 0.0

    @property
    def max_drawdown_pct(self) -> float:
        """Max peak-to-trough decline of the per-trade equity curve."""
        if not self.trades:
            return 0.0
        equity = self.starting_equity
        peak = equity
        mdd = 0.0
        for t in self.trades:
            equity += t.pnl
            peak = max(peak, equity)
            if peak > 0:
                mdd = min(mdd, (equity - peak) / peak)
        return round(abs(mdd) * 100, 4)

    @property
    def sharpe(self) -> Optional[float]:
        """Sharpe-like ratio of per-trade returns (not annualised)."""
        rets = [t.return_pct for t in self.trades]
        if len(rets) < 2:
            return None
        mean = sum(rets) / len(rets)
        var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
        sd = math.sqrt(var)
        return round(mean / sd, 3) if sd > 0 else None

    def metrics(self) -> Dict[str, Any]:
        return {
            "num_trades": self.num_trades,
            "wins": len(self.wins), "losses": len(self.losses),
            "win_rate_pct": self.win_rate,
            "total_return_pct": self.total_return_pct,
            "profit_factor": self.profit_factor,
            "avg_win_pct": self.avg_win_pct, "avg_loss_pct": self.avg_loss_pct,
            "max_drawdown_pct": self.max_drawdown_pct,
            "sharpe_per_trade": self.sharpe,
            "starting_equity": round(self.starting_equity, 2),
            "ending_equity": round(self.ending_equity, 2),
        }

    def to_dict(self, include_trades: bool = True) -> Dict[str, Any]:
        d = {
            "symbol": self.symbol, "interval": self.interval, "bars": self.bars,
            "metrics": self.metrics(), "assumptions": self.assumptions,
            "error": self.error,
            "disclaimer": "Historical backtest. In-sample to the strategy rules. "
                          "Not a guarantee of future performance.",
        }
        if include_trades:
            d["trades"] = [t.to_dict() for t in self.trades]
        return d


# ── Engine ──────────────────────────────────────────────────────────────────

class BacktestEngine:
    """Replays a strategy over a CandleSeries with no look-ahead."""

    def __init__(self, risk_budget: float = 10_000.0,
                 max_hold_bars: int = 20, warmup: int = 30) -> None:
        self.settings = get_settings()
        self.risk_budget = risk_budget
        self.max_hold_bars = max_hold_bars
        self.warmup = warmup

    def _slippage(self, price: float, is_buy: bool) -> float:
        slip = price * (self.settings.slippage_bps / 10_000.0)
        return price + slip if is_buy else price - slip

    def _commission(self, notional: float) -> float:
        return notional * (self.settings.commission_bps / 10_000.0)

    def run(self, series: CandleSeries, strategy: Strategy) -> BacktestResult:
        if not series.ok or len(series.candles) < self.warmup + 5:
            return BacktestResult(symbol=series.symbol, interval=series.interval,
                                  bars=len(series.candles) if series.ok else 0,
                                  error="insufficient_candles")

        candles = series.candles
        n = len(candles)
        start_equity = self.settings.starting_cash
        equity = start_equity
        trades: List[TradeRecord] = []

        i = self.warmup
        while i < n - 1:
            # Strategy sees ONLY candles[0..i] -- strict no look-ahead.
            signal = strategy.decide(candles[: i + 1])
            if not signal.enter_long or signal.stop is None or signal.target is None:
                i += 1
                continue

            # Enter at NEXT bar's open (cannot fill on the signal bar's close).
            entry_bar = candles[i + 1]
            raw_entry = entry_bar.open
            if raw_entry <= 0:
                i += 1
                continue
            entry_price = self._slippage(raw_entry, is_buy=True)
            risk_per_share = entry_price - signal.stop
            if risk_per_share <= 0:
                i += 1
                continue
            qty = int(self.risk_budget // risk_per_share)
            if qty <= 0:
                i += 1
                continue

            entry_commission = self._commission(entry_price * qty)
            trade = TradeRecord(entry_index=i + 1, entry_time=entry_bar.timestamp,
                                entry_price=entry_price, quantity=qty,
                                commission=entry_commission)

            # Walk forward from the bar AFTER entry, checking exits.
            exit_done = False
            for j in range(i + 2, min(n, i + 2 + self.max_hold_bars)):
                bar = candles[j]
                # Conservative: if both stop and target are touched in the same
                # bar, assume the stop hit first (worse case).
                if bar.low <= signal.stop:
                    self._close(trade, j, bar.timestamp, signal.stop, "stop")
                    exit_done = True
                    break
                if bar.high >= signal.target:
                    self._close(trade, j, bar.timestamp, signal.target, "target")
                    exit_done = True
                    break
            if not exit_done:
                # Time exit at the last allowed bar's close.
                j = min(n - 1, i + 1 + self.max_hold_bars)
                self._close(trade, j, candles[j].timestamp, candles[j].close, "time")

            equity += trade.pnl
            trades.append(trade)
            # Resume scanning after this trade's exit (no overlapping trades).
            i = trade.exit_index + 1

        return BacktestResult(
            symbol=series.symbol, interval=series.interval, bars=n,
            trades=trades, starting_equity=start_equity, ending_equity=equity,
            assumptions={
                "commission_bps": self.settings.commission_bps,
                "slippage_bps": self.settings.slippage_bps,
                "risk_budget": self.risk_budget,
                "max_hold_bars": self.max_hold_bars,
                "warmup_bars": self.warmup,
                "entry": "next-bar open", "stop_first_on_tie": True,
            })

    def _close(self, trade: TradeRecord, idx: int, ts: float,
               raw_exit: float, reason: str) -> None:
        exit_price = self._slippage(raw_exit, is_buy=False)
        exit_commission = self._commission(exit_price * trade.quantity)
        trade.exit_index = idx
        trade.exit_time = ts
        trade.exit_price = exit_price
        trade.exit_reason = reason
        trade.commission += exit_commission
        gross = (exit_price - trade.entry_price) * trade.quantity
        trade.pnl = gross - trade.commission
        trade.return_pct = ((exit_price - trade.entry_price) / trade.entry_price * 100
                            if trade.entry_price else 0.0)
