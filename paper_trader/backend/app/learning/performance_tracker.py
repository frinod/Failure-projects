"""
app/learning/performance_tracker.py
=====================================
Aggregates trade journal records into performance statistics for the
self-learning dashboard: win rate, profit factor, drawdown, agent accuracy,
strategy version history, and learning progress.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.learning.trade_journal import TradeRecord, get_journal


@dataclass
class PerformanceStats:
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    open_trades: int = 0
    win_rate: float = 0.0           # %
    total_pnl: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    profit_factor: float = 0.0      # gross_profit / gross_loss
    max_drawdown: float = 0.0       # peak-to-trough in currency
    max_drawdown_pct: float = 0.0
    sharpe_approx: float = 0.0      # simplified: mean/std of trade P&Ls
    expectancy: float = 0.0         # avg P&L per trade
    mistakes_detected: int = 0
    improvements_implemented: int = 0

    # Agent accuracy: how often did the debate verdict match the outcome?
    approve_and_win: int = 0
    approve_and_loss: int = 0
    reject_and_win: int = 0         # missed opportunities
    reject_and_loss: int = 0        # correct rejections
    judge_accuracy: float = 0.0     # % of approve->win + reject->loss

    # Repeated failure patterns
    top_failure_reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_trades": self.total_trades,
            "winning_trades": self.winning_trades,
            "losing_trades": self.losing_trades,
            "open_trades": self.open_trades,
            "win_rate": round(self.win_rate, 1),
            "total_pnl": round(self.total_pnl, 2),
            "avg_win": round(self.avg_win, 2),
            "avg_loss": round(self.avg_loss, 2),
            "profit_factor": round(self.profit_factor, 3),
            "max_drawdown": round(self.max_drawdown, 2),
            "max_drawdown_pct": round(self.max_drawdown_pct, 2),
            "sharpe_approx": round(self.sharpe_approx, 3),
            "expectancy": round(self.expectancy, 2),
            "mistakes_detected": self.mistakes_detected,
            "improvements_implemented": self.improvements_implemented,
            "judge_accuracy": round(self.judge_accuracy, 1),
            "approve_and_win": self.approve_and_win,
            "approve_and_loss": self.approve_and_loss,
            "reject_and_win": self.reject_and_win,
            "reject_and_loss": self.reject_and_loss,
            "top_failure_reasons": self.top_failure_reasons,
        }


def compute_stats() -> PerformanceStats:
    """Compute performance statistics from the trade journal."""
    journal = get_journal()
    records = journal.all()
    closed = [r for r in records if r.outcome in ("win", "loss", "breakeven")]
    wins = [r for r in closed if r.outcome == "win"]
    losses = [r for r in closed if r.outcome == "loss"]
    open_t = [r for r in records if r.outcome == "open"]

    s = PerformanceStats()
    s.total_trades = len(closed)
    s.winning_trades = len(wins)
    s.losing_trades = len(losses)
    s.open_trades = len(open_t)

    if closed:
        s.win_rate = len(wins) / len(closed) * 100
        pnls = [r.pnl for r in closed if r.pnl is not None]
        s.total_pnl = sum(pnls)
        s.expectancy = s.total_pnl / len(closed) if closed else 0.0

        win_pnls = [r.pnl for r in wins if r.pnl is not None]
        loss_pnls = [abs(r.pnl) for r in losses if r.pnl is not None]
        s.avg_win = sum(win_pnls) / len(win_pnls) if win_pnls else 0.0
        s.avg_loss = sum(loss_pnls) / len(loss_pnls) if loss_pnls else 0.0

        gross_profit = sum(win_pnls)
        gross_loss = sum(loss_pnls)
        s.profit_factor = gross_profit / gross_loss if gross_loss > 0 else (
            float("inf") if gross_profit > 0 else 0.0)

        # Drawdown: running equity curve
        equity = 0.0
        peak = 0.0
        max_dd = 0.0
        for r in sorted(closed, key=lambda x: x.exit_time or 0):
            equity += (r.pnl or 0)
            if equity > peak:
                peak = equity
            dd = peak - equity
            if dd > max_dd:
                max_dd = dd
        s.max_drawdown = max_dd
        s.max_drawdown_pct = (max_dd / peak * 100) if peak > 0 else 0.0

        # Simplified Sharpe
        if len(pnls) > 1:
            import statistics
            mean = statistics.mean(pnls)
            std = statistics.stdev(pnls)
            s.sharpe_approx = mean / std if std > 0 else 0.0

    # Judge accuracy
    for r in closed:
        if r.debate_verdict == "approve":
            if r.outcome == "win":
                s.approve_and_win += 1
            else:
                s.approve_and_loss += 1
        elif r.debate_verdict in ("reject", "abstain"):
            if r.outcome == "loss":
                s.reject_and_loss += 1
            else:
                s.reject_and_win += 1

    total_judge = s.approve_and_win + s.approve_and_loss + s.reject_and_loss + s.reject_and_win
    if total_judge > 0:
        s.judge_accuracy = (s.approve_and_win + s.reject_and_loss) / total_judge * 100

    # Failure analysis stats
    analysed = [r for r in losses if r.failure_analysed]
    s.mistakes_detected = len(analysed)
    s.improvements_implemented = sum(len(r.improvement_suggestions) for r in analysed)

    # Top repeated failure reasons
    from collections import Counter
    all_reasons = [reason for r in analysed for reason in r.failure_reasons]
    if all_reasons:
        top = Counter(all_reasons).most_common(5)
        s.top_failure_reasons = [r for r, _ in top]

    return s
