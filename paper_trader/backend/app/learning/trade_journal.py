"""
app/learning/trade_journal.py
==============================
Records every paper trade with its full analysis context (debate result,
agent arguments, entry/exit, P&L). Persists to SQLite via app/core/db.py.
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class TradeRecord:
    id: str
    symbol: str
    side: str                        # buy / sell
    entry_price: float
    exit_price: Optional[float]
    quantity: int
    pnl: Optional[float]             # realised P&L (None while open)
    outcome: str                     # open / win / loss / breakeven
    entry_time: float
    exit_time: Optional[float]

    # Analysis context at entry
    ta_signal: Optional[str] = None
    ta_score: Optional[float] = None
    mc_prob_up: Optional[float] = None
    fundamental_bias: Optional[str] = None
    news_bias: Optional[str] = None
    debate_verdict: Optional[str] = None
    bull_confidence: Optional[float] = None
    bear_confidence: Optional[float] = None
    net_edge: Optional[float] = None
    reward_risk: Optional[float] = None
    stop_price: Optional[float] = None
    target_price: Optional[float] = None

    # Failure analysis (populated after loss)
    failure_reasons: List[str] = field(default_factory=list)
    improvement_suggestions: List[str] = field(default_factory=list)
    failure_analysed: bool = False

    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "symbol": self.symbol, "side": self.side,
            "entry_price": self.entry_price, "exit_price": self.exit_price,
            "quantity": self.quantity, "pnl": self.pnl, "outcome": self.outcome,
            "entry_time": self.entry_time, "exit_time": self.exit_time,
            "ta_signal": self.ta_signal, "ta_score": self.ta_score,
            "mc_prob_up": self.mc_prob_up, "fundamental_bias": self.fundamental_bias,
            "news_bias": self.news_bias, "debate_verdict": self.debate_verdict,
            "bull_confidence": self.bull_confidence, "bear_confidence": self.bear_confidence,
            "net_edge": self.net_edge, "reward_risk": self.reward_risk,
            "stop_price": self.stop_price, "target_price": self.target_price,
            "failure_reasons": self.failure_reasons,
            "improvement_suggestions": self.improvement_suggestions,
            "failure_analysed": self.failure_analysed,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "TradeRecord":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


class TradeJournal:
    """Persists trade records to SQLite. Singleton via get_journal()."""

    _TABLE = "trade_journal"

    def __init__(self) -> None:
        from app.core.db import _connect
        self._conn = _connect()
        if self._conn is not None:
            self._conn.execute(
                f"CREATE TABLE IF NOT EXISTS {self._TABLE} "
                "(id TEXT PRIMARY KEY, data TEXT NOT NULL)"
            )
            self._conn.commit()

    def record_entry(self, symbol: str, side: str, quantity: int,
                     entry_price: float, stop: float, target: float,
                     context: Dict[str, Any]) -> TradeRecord:
        rec = TradeRecord(
            id=str(uuid.uuid4())[:12],
            symbol=symbol, side=side, quantity=quantity,
            entry_price=entry_price, exit_price=None,
            pnl=None, outcome="open",
            entry_time=time.time(), exit_time=None,
            stop_price=stop, target_price=target,
            ta_signal=context.get("ta_signal"),
            ta_score=context.get("ta_score"),
            mc_prob_up=context.get("mc_prob_up"),
            fundamental_bias=context.get("fundamental_bias"),
            news_bias=context.get("news_bias"),
            debate_verdict=context.get("debate_verdict"),
            bull_confidence=context.get("bull_confidence"),
            bear_confidence=context.get("bear_confidence"),
            net_edge=context.get("net_edge"),
            reward_risk=context.get("reward_risk"),
        )
        self._save(rec)
        return rec

    def record_exit(self, trade_id: str, exit_price: float, pnl: float) -> Optional[TradeRecord]:
        rec = self.get(trade_id)
        if rec is None:
            return None
        rec.exit_price = exit_price
        rec.pnl = round(pnl, 2)
        rec.exit_time = time.time()
        if pnl > 0:
            rec.outcome = "win"
        elif pnl < 0:
            rec.outcome = "loss"
        else:
            rec.outcome = "breakeven"
        self._save(rec)
        return rec

    def get(self, trade_id: str) -> Optional[TradeRecord]:
        if self._conn is None:
            return None
        try:
            row = self._conn.execute(
                f"SELECT data FROM {self._TABLE} WHERE id=?", (trade_id,)
            ).fetchone()
            if row is None:
                return None
            return TradeRecord.from_dict(json.loads(row[0]))
        except Exception:
            return None

    def all(self) -> List[TradeRecord]:
        if self._conn is None:
            return []
        try:
            rows = self._conn.execute(f"SELECT data FROM {self._TABLE}").fetchall()
        except Exception:
            return []
        out = []
        for (data,) in rows:
            try:
                out.append(TradeRecord.from_dict(json.loads(data)))
            except Exception:
                pass
        return out

    def losses(self) -> List[TradeRecord]:
        return [r for r in self.all() if r.outcome == "loss"]

    def wins(self) -> List[TradeRecord]:
        return [r for r in self.all() if r.outcome == "win"]

    def open_trades(self) -> List[TradeRecord]:
        return [r for r in self.all() if r.outcome == "open"]

    def _save(self, rec: TradeRecord) -> None:
        if self._conn is None:
            return
        try:
            self._conn.execute(
                f"INSERT OR REPLACE INTO {self._TABLE} (id, data) VALUES (?, ?)",
                (rec.id, json.dumps(rec.to_dict()))
            )
            self._conn.commit()
        except Exception:
            pass

    def update(self, rec: TradeRecord) -> None:
        self._save(rec)


_journal: Optional[TradeJournal] = None


def get_journal() -> TradeJournal:
    global _journal
    if _journal is None:
        _journal = TradeJournal()
    return _journal
