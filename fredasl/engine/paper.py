"""Paper-trading engine core.

Simulates order execution for Indian equities with slippage, realistic
costs, stop-loss / target / trailing stop, risk limits, duplicate-order
protection and a persistent trade journal.

Nothing here talks to a real broker. There is no code path that can place a
real order.
"""
from __future__ import annotations
import json
import math
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import Optional

from .costs import CostConfig, DEFAULT_COSTS, compute_costs


class RejectedOrder(Exception):
    """Raised when an order fails validation or a risk check."""


@dataclass
class RiskLimits:
    max_position_pct: float = 0.25        # max notional per position, % of equity
    max_open_positions: int = 5
    max_daily_loss_pct: float = 0.03      # halt new entries after this daily loss
    max_risk_per_trade_pct: float = 0.01  # |entry - stop| * qty, % of equity
    require_stop_loss: bool = True


@dataclass
class Position:
    id: str
    symbol: str
    side: str                 # "LONG" or "SHORT"
    qty: int
    avg_price: float
    product: str              # "MIS" intraday, "CNC" delivery
    opened_at: float
    stop_loss: Optional[float] = None
    target: Optional[float] = None
    trail_pct: Optional[float] = None     # trailing distance as fraction, e.g. 0.01
    trail_ref: Optional[float] = None     # best price seen since entry
    entry_cost_per_share: float = 0.0
    meta: dict = field(default_factory=dict)
    initial_stop: Optional[float] = None
    hi: float = 0.0           # highest / lowest price seen since entry (for MFE / MAE)
    lo: float = 0.0
    bars: int = 0

    @property
    def direction(self) -> int:
        return 1 if self.side == "LONG" else -1


@dataclass
class Order:
    id: str
    client_id: str
    symbol: str
    side: str                 # "BUY" / "SELL"
    qty: int
    order_type: str           # "MARKET" / "LIMIT"
    limit_price: Optional[float]
    product: str
    stop_loss: Optional[float]
    target: Optional[float]
    trail_pct: Optional[float]
    status: str = "PENDING"   # PENDING / FILLED / REJECTED / CANCELLED
    fill_price: Optional[float] = None
    created_at: float = 0.0
    reason: str = ""
    meta: dict = field(default_factory=dict)


class PaperBroker:
    def __init__(self, capital: float = 1_000_000.0, slippage_bps: float = 5.0,
                 risk: Optional[RiskLimits] = None, cost_cfg: CostConfig = DEFAULT_COSTS,
                 db_path: str = ":memory:", persist: bool = True, restore: bool = False):
        self.initial_capital = float(capital)
        self.cash = float(capital)
        self.slippage = slippage_bps / 10_000.0
        self.slip_by_symbol: dict[str, float] = {}
        self.risk = risk or RiskLimits()
        self.cost_cfg = cost_cfg
        self.positions: dict[str, Position] = {}
        self.orders: list[Order] = []
        self.trades: list[dict] = []
        self.equity_curve: list[tuple[float, float]] = []
        self.prices: dict[str, float] = {}
        self.last_ts: dict[str, float] = {}   # timestamp of the latest bar per symbol (sim or real)
        self.daily_net_pnl = 0.0
        self.halted = False
        self.halt_reason = ""
        self._client_ids: dict[str, Order] = {}
        self._pending: list[Order] = []
        self.listeners: list = []             # callables(trade_dict) run after every closed trade
        self._lock = threading.RLock()
        self._db = None
        if persist:
            self._db = sqlite3.connect(db_path, check_same_thread=False)
            self._db.execute("CREATE TABLE IF NOT EXISTS trades (id TEXT PRIMARY KEY, data TEXT)")
            self._db.execute("CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, data TEXT)")
            self._db.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)")
            self._db.commit()
            if restore:
                self.load_state()

    # ------------------------------------------------------------ helpers
    def _slip(self, price: float, side: str, symbol: Optional[str] = None) -> float:
        """Adverse slippage: buyers pay more, sellers receive less. Per-symbol override (illiquid stocks slip more)."""
        sl = self.slip_by_symbol.get(symbol, self.slippage) if symbol else self.slippage
        return price * (1 + sl) if side == "BUY" else price * (1 - sl)

    def equity(self) -> float:
        with self._lock:
            value = self.cash
            for p in self.positions.values():
                px = self.prices.get(p.symbol, p.avg_price)
                value += p.direction * p.qty * px
            return value

    def _save_order(self, o: Order):
        if self._db is None:
            return
        self._db.execute("INSERT OR REPLACE INTO orders VALUES (?,?)", (o.id, json.dumps(asdict(o), default=_js)))
        self._db.commit()

    def _save_trade(self, t: dict):
        if self._db is None:
            return
        self._db.execute("INSERT OR REPLACE INTO trades VALUES (?,?)", (t["id"], json.dumps(t, default=_js)))
        self._db.commit()

    def save_state(self):
        """Persist cash, positions and risk counters so a restart can resume."""
        if self._db is None:
            return
        state = {"cash": self.cash, "daily_net_pnl": self.daily_net_pnl, "halted": self.halted,
                 "halt_reason": self.halt_reason, "positions": [asdict(p) for p in self.positions.values()],
                 "pending": [asdict(o) for o in self._pending], "prices": self.prices, "last_ts": self.last_ts}
        self._db.execute("INSERT OR REPLACE INTO kv VALUES ('state', ?)", (json.dumps(state, default=_js),))
        self._db.commit()

    def load_state(self) -> bool:
        if self._db is None:
            return False
        row = self._db.execute("SELECT v FROM kv WHERE k='state'").fetchone()
        for (data,) in self._db.execute("SELECT data FROM trades"):
            self.trades.append(json.loads(data))
        self.trades.sort(key=lambda t: t["closed_at"])
        if not row:
            return False
        st = json.loads(row[0])
        self.cash, self.daily_net_pnl = st["cash"], st["daily_net_pnl"]
        self.halted, self.halt_reason = st["halted"], st["halt_reason"]
        self.positions = {d["symbol"]: Position(**d) for d in st["positions"]}
        self._pending = [Order(**d) for d in st.get("pending", [])]
        self.orders.extend(self._pending)
        self.prices.update(st.get("prices", {}))
        self.last_ts.update(st.get("last_ts", {}))
        return True

    # ------------------------------------------------------------ orders
    def place_order(self, symbol: str, side: str, qty: int, order_type: str = "MARKET",
                    limit_price: Optional[float] = None, product: str = "MIS",
                    stop_loss: Optional[float] = None, target: Optional[float] = None,
                    trail_pct: Optional[float] = None, client_id: Optional[str] = None,
                    meta: Optional[dict] = None) -> Order:
        """Validate and submit an order. Market orders fill immediately at the
        last known price plus slippage; limit orders wait for on_tick().

        Passing the same client_id twice returns the original order instead of
        creating a duplicate.
        """
        with self._lock:
            if client_id and client_id in self._client_ids:
                return self._client_ids[client_id]

            side, order_type, product = side.upper(), order_type.upper(), product.upper()
            order = Order(id=uuid.uuid4().hex[:12], client_id=client_id or uuid.uuid4().hex[:12],
                          symbol=symbol, side=side, qty=int(qty), order_type=order_type,
                          limit_price=limit_price, product=product, stop_loss=stop_loss,
                          target=target, trail_pct=trail_pct, created_at=time.time(),
                          meta=meta or {})
            self._client_ids[order.client_id] = order
            self.orders.append(order)
            try:
                self._validate(order)
            except RejectedOrder as e:
                order.status, order.reason = "REJECTED", str(e)
                self._save_order(order)
                raise
            if order_type == "MARKET":
                self._fill(order, self.prices[symbol], self.last_ts.get(symbol, time.time()))
            else:
                self._pending.append(order)
            self._save_order(order)
            self._trim_orders()
            self.save_state()
            return order

    def _trim_orders(self, keep: int = 1000):
        if len(self.orders) > keep * 2:
            dead = self.orders[:-keep]
            self.orders = self.orders[-keep:]
            for o in dead:
                if o.status != "PENDING":
                    self._client_ids.pop(o.client_id, None)

    def cancel_order(self, order_id: str) -> bool:
        with self._lock:
            for o in self.orders:
                if o.id == order_id and o.status == "PENDING":
                    o.status = "CANCELLED"
                    self._pending = [x for x in self._pending if x.id != o.id]
                    self._save_order(o)
                    self.save_state()
                    return True
            return False

    def preview_order(self, symbol: str, side: str, qty: int, order_type: str = "MARKET",
                      limit_price: Optional[float] = None, product: str = "MIS",
                      stop_loss: Optional[float] = None, target: Optional[float] = None) -> dict:
        """Dry-run: would this order pass every validation and risk rule right now?
        Changes nothing."""
        with self._lock:
            o = Order(id="preview", client_id="preview", symbol=symbol, side=side.upper(), qty=int(qty),
                      order_type=order_type.upper(), limit_price=limit_price, product=product.upper(),
                      stop_loss=stop_loss, target=target, trail_pct=None)
            try:
                self._validate(o)
                return {"ok": True, "reason": ""}
            except RejectedOrder as e:
                return {"ok": False, "reason": str(e)}

    def size_for_risk(self, symbol: str, entry: float, stop: float) -> int:
        """Largest quantity that respects per-trade risk, position-size and cash limits."""
        with self._lock:
            per_share = abs(entry - stop)
            if per_share <= 0 or entry <= 0:
                return 0
            equity = self.equity()
            by_risk = self.risk.max_risk_per_trade_pct * equity * 0.98 / per_share
            existing = self.positions[symbol].qty * self.positions[symbol].avg_price if symbol in self.positions else 0.0
            by_size = (self.risk.max_position_pct * equity * 0.98 - existing) / entry
            by_cash = self.cash * 0.98 / entry
            return max(0, int(math.floor(min(by_risk, by_size, by_cash))))

    def _validate(self, o: Order):
        if o.side not in ("BUY", "SELL"):
            raise RejectedOrder("side must be BUY or SELL")
        if o.order_type not in ("MARKET", "LIMIT"):
            raise RejectedOrder("order_type must be MARKET or LIMIT")
        if o.product not in ("MIS", "CNC"):
            raise RejectedOrder("product must be MIS or CNC")
        if o.qty <= 0:
            raise RejectedOrder("quantity must be a positive whole number")
        if o.symbol not in self.prices:
            raise RejectedOrder(f"no market price for {o.symbol}")
        if o.order_type == "LIMIT" and (not o.limit_price or o.limit_price <= 0):
            raise RejectedOrder("limit order needs a positive limit price")

        pos = self.positions.get(o.symbol)
        closing = pos is not None and (
            (pos.side == "LONG" and o.side == "SELL") or (pos.side == "SHORT" and o.side == "BUY"))
        if closing:
            if o.qty > pos.qty:
                raise RejectedOrder(f"cannot close {o.qty}: position is only {pos.qty} (flipping not supported)")
            return  # exits are never blocked by risk limits

        # ---- everything below applies to NEW or ADDED exposure ----
        if self.halted:
            raise RejectedOrder(f"trading halted: {self.halt_reason}")
        if o.side == "SELL" and o.product == "CNC":
            raise RejectedOrder("short selling is only allowed for intraday (MIS)")
        if pos is not None and pos.product != o.product:
            raise RejectedOrder("cannot mix MIS and CNC in the same symbol")
        if pos is None and len(self.positions) >= self.risk.max_open_positions:
            raise RejectedOrder(f"max open positions ({self.risk.max_open_positions}) reached")

        ref = o.limit_price if o.order_type == "LIMIT" else self.prices[o.symbol]
        equity = self.equity()
        existing = pos.qty * pos.avg_price if pos else 0.0
        notional = o.qty * ref + existing
        if notional > self.risk.max_position_pct * equity:
            raise RejectedOrder(f"position size {notional:,.0f} exceeds "
                                f"{self.risk.max_position_pct:.0%} of equity")
        if o.qty * ref > self.cash:
            raise RejectedOrder("insufficient cash")

        if self.risk.require_stop_loss and o.stop_loss is None:
            raise RejectedOrder("a stop-loss is required by risk rules")
        if o.stop_loss is not None:
            wrong_side = (o.side == "BUY" and o.stop_loss >= ref) or (o.side == "SELL" and o.stop_loss <= ref)
            if wrong_side:
                raise RejectedOrder("stop-loss is on the wrong side of the entry price")
            risk_amt = abs(ref - o.stop_loss) * o.qty
            if risk_amt > self.risk.max_risk_per_trade_pct * equity:
                raise RejectedOrder(f"risk {risk_amt:,.0f} exceeds "
                                    f"{self.risk.max_risk_per_trade_pct:.1%} of equity per trade")
        if o.target is not None:
            wrong_side = (o.side == "BUY" and o.target <= ref) or (o.side == "SELL" and o.target >= ref)
            if wrong_side:
                raise RejectedOrder("target is on the wrong side of the entry price")

    # ------------------------------------------------------------ fills
    def _fill(self, o: Order, base_price: float, ts: float):
        fill = round(self._slip(base_price, o.side, o.symbol), 2)
        o.status, o.fill_price = "FILLED", fill
        pos = self.positions.get(o.symbol)
        closing = pos is not None and (
            (pos.side == "LONG" and o.side == "SELL") or (pos.side == "SHORT" and o.side == "BUY"))
        if closing:
            self._reduce(pos, o.qty, fill, ts, exit_reason="MANUAL", entry_order=o)
        else:
            self._open(o, fill, ts)
        self._save_order(o)

    def _open(self, o: Order, fill: float, ts: float):
        cost = compute_costs(o.side, o.qty, fill, o.product, self.cost_cfg)["total"]
        cps = cost / o.qty
        pos = self.positions.get(o.symbol)
        if o.side == "BUY":
            self.cash -= o.qty * fill + cost
        else:
            self.cash += o.qty * fill - cost
        if pos is None:
            pos = Position(id=uuid.uuid4().hex[:12], symbol=o.symbol,
                           side="LONG" if o.side == "BUY" else "SHORT", qty=o.qty,
                           avg_price=fill, product=o.product, opened_at=ts,
                           stop_loss=o.stop_loss, target=o.target, trail_pct=o.trail_pct,
                           trail_ref=fill, entry_cost_per_share=cps, meta=dict(o.meta),
                           initial_stop=o.stop_loss, hi=fill, lo=fill)
            self.positions[o.symbol] = pos
        else:  # add to existing position, average the price and entry cost
            total = pos.qty + o.qty
            pos.avg_price = (pos.avg_price * pos.qty + fill * o.qty) / total
            pos.entry_cost_per_share = (pos.entry_cost_per_share * pos.qty + cost) / total
            pos.qty = total
            if o.stop_loss is not None:
                pos.stop_loss = o.stop_loss
            if o.target is not None:
                pos.target = o.target
            if o.trail_pct is not None:
                pos.trail_pct = o.trail_pct

    def _reduce(self, pos: Position, qty: int, exit_px: float, ts: float,
                exit_reason: str, entry_order: Optional[Order] = None):
        exit_side = "SELL" if pos.side == "LONG" else "BUY"
        exit_cost = compute_costs(exit_side, qty, exit_px, pos.product, self.cost_cfg)["total"]
        if pos.side == "LONG":
            self.cash += qty * exit_px - exit_cost
        else:
            self.cash -= qty * exit_px + exit_cost
        gross = (exit_px - pos.avg_price) * qty * pos.direction
        entry_cost = pos.entry_cost_per_share * qty
        net = gross - entry_cost - exit_cost
        trade = {
            "id": uuid.uuid4().hex[:12], "symbol": pos.symbol, "side": pos.side, "qty": qty,
            "product": pos.product, "entry_price": round(pos.avg_price, 2),
            "exit_price": round(exit_px, 2), "opened_at": pos.opened_at, "closed_at": ts,
            "exit_reason": exit_reason, "gross_pnl": round(gross, 2),
            "costs": round(entry_cost + exit_cost, 2), "net_pnl": round(net, 2),
            "stop_loss": pos.stop_loss, "target": pos.target, "initial_stop": pos.initial_stop,
            "bars_held": pos.bars, "entry_extreme_hi": round(pos.hi, 2), "entry_extreme_lo": round(pos.lo, 2),
            "meta": pos.meta,   # original analysis, agent arguments, judge decision
        }
        self.trades.append(trade)
        self._save_trade(trade)
        self.daily_net_pnl += net
        pos.qty -= qty
        if pos.qty == 0:
            del self.positions[pos.symbol]
        limit = -self.risk.max_daily_loss_pct * self.initial_capital
        if self.daily_net_pnl <= limit and not self.halted:
            self.halted = True
            self.halt_reason = f"daily loss limit reached ({self.daily_net_pnl:,.0f})"
        self.save_state()
        for cb in list(self.listeners):
            try:
                cb(trade)
            except Exception:   # a faulty listener must never break trading
                pass

    # ------------------------------------------------------------ market events
    def on_bar(self, symbol: str, o: float, h: float, l: float, c: float, ts: Optional[float] = None):
        """Feed one price bar. Fills pending limit orders and triggers
        stop-loss / target / trailing exits. Stops are checked BEFORE targets
        within the same bar, which is the conservative assumption."""
        ts = ts or time.time()
        with self._lock:
            self.prices[symbol] = c
            self.last_ts[symbol] = ts
            pos0 = self.positions.get(symbol)
            if pos0 is not None:
                pos0.bars += 1
                pos0.hi, pos0.lo = max(pos0.hi, h), min(pos0.lo, l)
            # 1) pending limit entries / exits
            for order in [x for x in self._pending if x.symbol == symbol]:
                if order.order_type != "LIMIT":
                    continue
                if order.side == "BUY" and l <= order.limit_price:
                    self._try_fill_pending(order, min(order.limit_price, o), ts)
                elif order.side == "SELL" and h >= order.limit_price:
                    self._try_fill_pending(order, max(order.limit_price, o), ts)
            # 2) exits on open position
            pos = self.positions.get(symbol)
            if pos is not None:
                self._check_exits(pos, o, h, l, ts)
            pos = self.positions.get(symbol)
            if pos is not None and pos.trail_pct:
                # trailing uses this bar's extreme only AFTER exits were tested (no look-ahead)
                if pos.side == "LONG":
                    pos.trail_ref = max(pos.trail_ref or pos.avg_price, h)
                    new_sl = pos.trail_ref * (1 - pos.trail_pct)
                    if pos.stop_loss is None or new_sl > pos.stop_loss:
                        pos.stop_loss = round(new_sl, 2)
                else:
                    pos.trail_ref = min(pos.trail_ref or pos.avg_price, l)
                    new_sl = pos.trail_ref * (1 + pos.trail_pct)
                    if pos.stop_loss is None or new_sl < pos.stop_loss:
                        pos.stop_loss = round(new_sl, 2)

    def mark(self, symbol: str, price: float, ts: Optional[float] = None):
        """Set the last price without running exit logic (e.g. to the next bar's open
        before an entry order, so entries fill at the open)."""
        with self._lock:
            self.prices[symbol] = price
            if ts is not None:
                self.last_ts[symbol] = ts

    def _try_fill_pending(self, order: Order, base: float, ts: float):
        try:
            order.status = "PENDING"
            self._validate(order)
        except RejectedOrder as e:
            order.status, order.reason = "REJECTED", str(e)
            self._pending = [x for x in self._pending if x.id != order.id]
            self._save_order(order)
            return
        # limit orders fill at the limit (or better) with no extra slippage
        saved, self.slippage = self.slippage, 0.0
        try:
            self._fill(order, base, ts)
        finally:
            self.slippage = saved
            self._pending = [x for x in self._pending if x.id != order.id]

    def _check_exits(self, pos: Position, o: float, h: float, l: float, ts: float):
        if pos.side == "LONG":
            if pos.stop_loss is not None and l <= pos.stop_loss:
                px = min(pos.stop_loss, o)  # gap-down: fill at the open, not the stop
                self._reduce(pos, pos.qty, self._slip(px, "SELL", pos.symbol), ts, "STOP_LOSS")
            elif pos.target is not None and h >= pos.target:
                self._reduce(pos, pos.qty, max(pos.target, o), ts, "TARGET")
        else:
            if pos.stop_loss is not None and h >= pos.stop_loss:
                px = max(pos.stop_loss, o)
                self._reduce(pos, pos.qty, self._slip(px, "BUY", pos.symbol), ts, "STOP_LOSS")
            elif pos.target is not None and l <= pos.target:
                self._reduce(pos, pos.qty, min(pos.target, o), ts, "TARGET")

    def close_position(self, symbol: str, reason: str = "MANUAL") -> bool:
        with self._lock:
            pos = self.positions.get(symbol)
            if pos is None:
                return False
            side = "SELL" if pos.side == "LONG" else "BUY"
            px = round(self._slip(self.prices[symbol], side, symbol), 2)
            self._reduce(pos, pos.qty, px, self.last_ts.get(symbol, time.time()), reason)
            return True

    def square_off_intraday(self):
        """Close every MIS position (call shortly before 15:30 IST)."""
        with self._lock:
            for sym in [s for s, p in self.positions.items() if p.product == "MIS"]:
                self.close_position(sym, "SQUARE_OFF")

    def new_trading_day(self):
        with self._lock:
            self.daily_net_pnl = 0.0
            self.halted = False
            self.halt_reason = ""
    
    def snapshot(self, ts: Optional[float] = None):
        with self._lock:
            self.equity_curve.append((ts or time.time(), round(self.equity(), 2)))
            if len(self.equity_curve) > 5000:
                self.equity_curve = self.equity_curve[-5000:]

    # ------------------------------------------------------------ reporting
    def positions_view(self) -> list[dict]:
        with self._lock:
            out = []
            for p in self.positions.values():
                px = self.prices.get(p.symbol, p.avg_price)
                out.append({
                    "symbol": p.symbol, "side": p.side, "qty": p.qty, "product": p.product,
                    "avg_price": round(p.avg_price, 2), "ltp": round(px, 2),
                    "stop_loss": p.stop_loss, "target": p.target, "trail_pct": p.trail_pct,
                    "unrealized_pnl": round((px - p.avg_price) * p.qty * p.direction, 2),
                    "opened_at": p.opened_at,
                })
            return out

    def summary(self) -> dict:
        with self._lock:
            peak, max_dd = self.initial_capital, 0.0
            for _, eq in self.equity_curve:
                peak = max(peak, eq)
                max_dd = max(max_dd, (peak - eq) / peak if peak else 0.0)
            return {
                **trade_stats(self.trades),
                "max_drawdown_pct": round(max_dd * 100, 2),
                "equity": round(self.equity(), 2), "cash": round(self.cash, 2),
                "initial_capital": self.initial_capital,
                "halted": self.halted, "halt_reason": self.halt_reason,
                "daily_net_pnl": round(self.daily_net_pnl, 2),
            }


def trade_stats(trades: list) -> dict:
    """Win/loss statistics for a list of closed trades."""
    wins = [t for t in trades if t["net_pnl"] > 0]
    losses = [t for t in trades if t["net_pnl"] <= 0]
    gross_win = sum(t["net_pnl"] for t in wins)
    gross_loss = -sum(t["net_pnl"] for t in losses)
    n = len(trades)
    return {
        "total_trades": n, "wins": len(wins), "losses": len(losses),
        "win_rate": round(len(wins) / n, 4) if n else 0.0,
        "profit_factor": round(gross_win / gross_loss, 3) if gross_loss else (None if not n else float("inf")),
        "avg_win": round(gross_win / len(wins), 2) if wins else 0.0,
        "avg_loss": round(-gross_loss / len(losses), 2) if losses else 0.0,
        "net_pnl": round(sum(t["net_pnl"] for t in trades), 2),
        "total_costs": round(sum(t["costs"] for t in trades), 2),
    }


def _js(o):
    """json default: numpy scalars / unknown objects -> plain Python."""
    try:
        return o.item()
    except AttributeError:
        return str(o)
