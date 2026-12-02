"""
app/paper/engine.py
===================
Paper trading engine -- simulated order execution against live quotes.

Design
------
  - Orders fill at the current live quote price, adjusted for commission and
    slippage from Settings (realistic, not idealised).
  - A Portfolio tracks cash, positions, realised P&L, and a trade log.
  - Positions use average-cost accounting. Selling more than held is rejected.
  - Unrealised P&L is marked to the latest quote on demand.

This is a SIMULATION. No real orders are placed. It is in-memory and resets
on restart (persistence can be added later).
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from app.connectors.registry import get_data_service
from app.core.config import get_settings


class OrderSide(str, Enum):
    BUY = "buy"
    SELL = "sell"


class OrderType(str, Enum):
    MARKET = "market"
    LIMIT = "limit"
    SL_M = "sl_m"       # stop-loss market: triggers a market order at trigger_price
    SL_L = "sl_l"       # stop-loss limit: triggers a limit order at limit_price


class ProductType(str, Enum):
    CNC = "cnc"         # delivery
    MIS = "mis"         # intraday (square-off intent; informational here)


class OrderStatus(str, Enum):
    FILLED = "filled"
    REJECTED = "rejected"
    PENDING = "pending"       # resting LIMIT order, not yet filled
    TRIGGER_PENDING = "trigger_pending"  # SL order waiting for trigger
    CANCELLED = "cancelled"


@dataclass
class Order:
    id: str
    symbol: str
    side: OrderSide
    quantity: int
    status: OrderStatus
    order_type: OrderType = OrderType.MARKET
    product: ProductType = ProductType.CNC
    limit_price: float = 0.0         # for LIMIT / SL_L
    trigger_price: float = 0.0       # for SL_M / SL_L
    requested_price: float = 0.0
    fill_price: float = 0.0          # price after slippage
    commission: float = 0.0
    realised_pnl: float = 0.0        # for SELL orders
    reason: str = ""                 # rejection reason, if any
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "symbol": self.symbol, "side": self.side.value,
            "quantity": self.quantity, "status": self.status.value,
            "order_type": self.order_type.value, "product": self.product.value,
            "limit_price": self.limit_price, "trigger_price": self.trigger_price,
            "requested_price": self.requested_price, "fill_price": self.fill_price,
            "commission": self.commission, "realised_pnl": round(self.realised_pnl, 2),
            "reason": self.reason, "timestamp": self.timestamp,
        }


@dataclass
class Position:
    symbol: str
    quantity: int = 0
    avg_cost: float = 0.0

    @property
    def cost_basis(self) -> float:
        return round(self.quantity * self.avg_cost, 2)

    def to_dict(self, last_price: Optional[float] = None) -> Dict[str, Any]:
        d = {"symbol": self.symbol, "quantity": self.quantity,
             "avg_cost": round(self.avg_cost, 4), "cost_basis": self.cost_basis}
        if last_price is not None and self.quantity > 0:
            market_value = last_price * self.quantity
            d["last_price"] = round(last_price, 4)
            d["market_value"] = round(market_value, 2)
            d["unrealised_pnl"] = round(market_value - self.cost_basis, 2)
            d["unrealised_pnl_pct"] = (round((market_value - self.cost_basis)
                                             / self.cost_basis * 100, 2)
                                       if self.cost_basis else 0.0)
        return d


class Portfolio:
    """A single paper-trading account."""

    def __init__(self, cash: Optional[float] = None) -> None:
        settings = get_settings()
        self.starting_cash = cash if cash is not None else settings.starting_cash
        self.cash = self.starting_cash
        self.positions: Dict[str, Position] = {}
        self.orders: List[Order] = []
        self.pending: List[Order] = []    # resting LIMIT orders
        self.realised_pnl = 0.0

    def _position(self, symbol: str) -> Position:
        return self.positions.setdefault(symbol, Position(symbol=symbol))

    def apply_buy(self, symbol: str, qty: int, fill: float, commission: float) -> Order:
        cost = qty * fill + commission
        order = Order(id=str(uuid.uuid4())[:8], symbol=symbol, side=OrderSide.BUY,
                      quantity=qty, status=OrderStatus.FILLED,
                      fill_price=fill, commission=commission)
        if qty <= 0:
            order.status = OrderStatus.REJECTED
            order.reason = "quantity must be positive"
        elif cost > self.cash:
            order.status = OrderStatus.REJECTED
            order.reason = f"insufficient cash (need {cost:.2f}, have {self.cash:.2f})"
        else:
            pos = self._position(symbol)
            total_cost = pos.avg_cost * pos.quantity + qty * fill
            pos.quantity += qty
            pos.avg_cost = total_cost / pos.quantity
            self.cash -= cost
        self.orders.append(order)
        return order

    def apply_sell(self, symbol: str, qty: int, fill: float, commission: float) -> Order:
        order = Order(id=str(uuid.uuid4())[:8], symbol=symbol, side=OrderSide.SELL,
                      quantity=qty, status=OrderStatus.FILLED,
                      fill_price=fill, commission=commission)
        pos = self.positions.get(symbol)
        if qty <= 0:
            order.status = OrderStatus.REJECTED
            order.reason = "quantity must be positive"
        elif pos is None or pos.quantity < qty:
            order.status = OrderStatus.REJECTED
            order.reason = f"insufficient shares (have {pos.quantity if pos else 0}, sell {qty})"
        else:
            proceeds = qty * fill - commission
            realised = (fill - pos.avg_cost) * qty - commission
            pos.quantity -= qty
            if pos.quantity == 0:
                pos.avg_cost = 0.0
            self.cash += proceeds
            self.realised_pnl += realised
            order.realised_pnl = realised
        self.orders.append(order)
        return order

    def snapshot(self, marks: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
        marks = marks or {}
        positions = []
        holdings_value = 0.0
        for sym, pos in self.positions.items():
            if pos.quantity <= 0:
                continue
            last = marks.get(sym)
            positions.append(pos.to_dict(last_price=last))
            if last is not None:
                holdings_value += last * pos.quantity
            else:
                holdings_value += pos.cost_basis
        equity = self.cash + holdings_value
        return {
            "starting_cash": round(self.starting_cash, 2),
            "cash": round(self.cash, 2),
            "holdings_value": round(holdings_value, 2),
            "equity": round(equity, 2),
            "realised_pnl": round(self.realised_pnl, 2),
            "total_return_pct": round((equity - self.starting_cash)
                                      / self.starting_cash * 100, 2),
            "positions": positions,
            "order_count": len(self.orders),
        }


class PaperTradingEngine:
    """Executes simulated orders at live prices with commission + slippage."""

    def __init__(self, portfolio: Optional[Portfolio] = None,
                 on_change=None) -> None:
        self.settings = get_settings()
        self.portfolio = portfolio or Portfolio()
        self._on_change = on_change   # called after every order (for persistence)

    def _persist(self) -> None:
        if self._on_change is not None:
            try:
                self._on_change(self.portfolio)
            except Exception:
                pass

    def _apply_slippage(self, price: float, side: OrderSide) -> float:
        slip = price * (self.settings.slippage_bps / 10_000.0)
        # Buyers pay a bit more, sellers get a bit less -- adverse slippage.
        return round(price + slip if side == OrderSide.BUY else price - slip, 4)

    def _commission(self, notional: float) -> float:
        return round(notional * (self.settings.commission_bps / 10_000.0), 4)

    async def _live_price(self, symbol: str) -> Optional[float]:
        quote = await get_data_service().get_quote(symbol)
        return quote.price if quote.ok else None

    def _fill(self, symbol: str, side: OrderSide, quantity: int,
              raw_price: float) -> Order:
        """Execute an immediate fill at raw_price (+slippage/commission)."""
        fill = self._apply_slippage(raw_price, side)
        commission = self._commission(fill * quantity)
        if side == OrderSide.BUY:
            order = self.portfolio.apply_buy(symbol, quantity, fill, commission)
        else:
            order = self.portfolio.apply_sell(symbol, quantity, fill, commission)
        order.requested_price = round(raw_price, 4)
        return order

    async def place_order(self, symbol: str, side: OrderSide, quantity: int,
                          order_type: OrderType = OrderType.MARKET,
                          limit_price: float = 0.0,
                          trigger_price: float = 0.0,
                          product: ProductType = ProductType.CNC) -> Order:
        """
        Unified order entry.
          MARKET  -> fills now at live price.
          LIMIT   -> fills now if marketable, else rests PENDING.
          SL_M    -> stop-loss market: rests TRIGGER_PENDING; when price crosses
                     trigger_price, fills at market.
          SL_L    -> stop-loss limit: rests TRIGGER_PENDING; when price crosses
                     trigger_price, becomes a resting LIMIT at limit_price.
        """
        price = await self._live_price(symbol)
        if price is None:
            order = Order(id=str(uuid.uuid4())[:8], symbol=symbol, side=side,
                          quantity=quantity, status=OrderStatus.REJECTED,
                          order_type=order_type, product=product,
                          limit_price=limit_price, trigger_price=trigger_price,
                          reason="no live price available")
            self.portfolio.orders.append(order)
            return order

        if order_type in (OrderType.SL_M, OrderType.SL_L) and trigger_price > 0:
            # Rest until the trigger is crossed.
            order = Order(id=str(uuid.uuid4())[:8], symbol=symbol, side=side,
                          quantity=quantity, status=OrderStatus.TRIGGER_PENDING,
                          order_type=order_type, product=product,
                          limit_price=limit_price, trigger_price=trigger_price,
                          requested_price=round(price, 4),
                          reason="waiting for stop trigger")
            self.portfolio.pending.append(order)
            self.portfolio.orders.append(order)
            self._persist()
            return order

        if order_type == OrderType.LIMIT and limit_price > 0:
            marketable = ((side == OrderSide.BUY and price <= limit_price) or
                          (side == OrderSide.SELL and price >= limit_price))
            if marketable:
                order = self._fill(symbol, side, quantity, min(price, limit_price)
                                   if side == OrderSide.BUY else max(price, limit_price))
                order.order_type = OrderType.LIMIT
                order.limit_price = limit_price
                order.product = product
                self._persist()
                return order
            order = Order(id=str(uuid.uuid4())[:8], symbol=symbol, side=side,
                          quantity=quantity, status=OrderStatus.PENDING,
                          order_type=OrderType.LIMIT, product=product,
                          limit_price=limit_price, requested_price=round(price, 4),
                          reason="resting until price crosses limit")
            self.portfolio.pending.append(order)
            self.portfolio.orders.append(order)
            self._persist()
            return order

        # MARKET order.
        order = self._fill(symbol, side, quantity, price)
        order.product = product
        self._persist()
        return order

    async def check_pending(self) -> List[Order]:
        """
        Check resting LIMIT and stop (SL) orders against the live price and
        fill/convert any that trigger. Returns orders actioned this pass.
        """
        if not self.portfolio.pending:
            return []
        actioned: List[Order] = []
        still: List[Order] = []
        for o in self.portfolio.pending:
            price = await self._live_price(o.symbol)
            if price is None:
                still.append(o)
                continue

            # Plain LIMIT resting order.
            if o.order_type == OrderType.LIMIT:
                crosses = ((o.side == OrderSide.BUY and price <= o.limit_price) or
                           (o.side == OrderSide.SELL and price >= o.limit_price))
                if not crosses:
                    still.append(o)
                    continue
                done = self._fill(o.symbol, o.side, o.quantity, o.limit_price)
                self._copy_fill(o, done, "limit crossed -> filled")
                actioned.append(o)
                continue

            # Stop-loss orders: a SELL stop triggers when price FALLS to/below
            # trigger; a BUY stop triggers when price RISES to/above trigger.
            if o.order_type in (OrderType.SL_M, OrderType.SL_L):
                triggered = ((o.side == OrderSide.SELL and price <= o.trigger_price) or
                             (o.side == OrderSide.BUY and price >= o.trigger_price))
                if not triggered:
                    still.append(o)
                    continue
                if o.order_type == OrderType.SL_M:
                    done = self._fill(o.symbol, o.side, o.quantity, price)
                    self._copy_fill(o, done, "stop triggered -> market fill")
                    actioned.append(o)
                else:  # SL_L -> convert to a resting LIMIT at limit_price
                    o.order_type = OrderType.LIMIT
                    o.status = OrderStatus.PENDING
                    o.reason = "stop triggered -> limit order active"
                    still.append(o)
                    actioned.append(o)
                continue

            still.append(o)
        self.portfolio.pending = still
        if actioned:
            self._persist()
        return actioned

    def _copy_fill(self, resting: Order, done: Order, reason: str) -> None:
        resting.status = done.status
        resting.fill_price = done.fill_price
        resting.commission = done.commission
        resting.realised_pnl = done.realised_pnl
        resting.reason = reason

    def cancel_order(self, order_id: str) -> bool:
        """Cancel a resting LIMIT order by id."""
        for o in self.portfolio.pending:
            if o.id == order_id:
                o.status = OrderStatus.CANCELLED
                o.reason = "cancelled by user"
                self.portfolio.pending.remove(o)
                self._persist()
                return True
        return False

    # Backwards-compatible convenience wrappers.
    async def buy(self, symbol: str, quantity: int) -> Order:
        return await self.place_order(symbol, OrderSide.BUY, quantity)

    async def sell(self, symbol: str, quantity: int) -> Order:
        return await self.place_order(symbol, OrderSide.SELL, quantity)

    async def portfolio_snapshot(self) -> Dict[str, Any]:
        marks: Dict[str, float] = {}
        for sym, pos in self.portfolio.positions.items():
            if pos.quantity > 0:
                p = await self._live_price(sym)
                if p is not None:
                    marks[sym] = p
        return self.portfolio.snapshot(marks=marks)


_engine: Optional[PaperTradingEngine] = None


def get_paper_engine() -> PaperTradingEngine:
    global _engine
    if _engine is None:
        # Load any persisted portfolio and persist after every order so paper
        # trades + P&L survive restarts.
        from app.paper.persistence import load_portfolio, save_portfolio
        _engine = PaperTradingEngine(portfolio=load_portfolio(),
                                     on_change=save_portfolio)
    return _engine
