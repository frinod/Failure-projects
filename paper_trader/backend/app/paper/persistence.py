"""
app/paper/persistence.py
========================
JSON persistence for the paper portfolio so trades and P&L survive restarts.

Design
------
  - save_portfolio(portfolio): writes cash, positions, orders, realised P&L.
  - load_portfolio(): reconstructs a Portfolio from disk, or returns a fresh
    one if no file exists / the file is corrupt (never raises).
  - Stored at data/portfolio.json.

This is deliberately simple (JSON, single file). A database can replace it
later behind the same two functions without touching the engine.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from app.paper.engine import (
    Order, OrderSide, OrderStatus, OrderType, Portfolio, Position, ProductType,
)

logger = logging.getLogger(__name__)

_PATH = Path(__file__).resolve().parents[2] / "data" / "portfolio.json"


def save_portfolio(portfolio: Portfolio, path: Optional[Path] = None) -> None:
    """Persist the portfolio to SQLite (JSON file fallback). Never raises."""
    data = {
        "starting_cash": portfolio.starting_cash,
        "cash": portfolio.cash,
        "realised_pnl": portfolio.realised_pnl,
        "positions": [
            {"symbol": pos.symbol, "quantity": pos.quantity, "avg_cost": pos.avg_cost}
            for pos in portfolio.positions.values() if pos.quantity > 0
        ],
        "orders": [o.to_dict() for o in portfolio.orders],
    }
    # Primary: SQLite kv store.
    if path is None:
        try:
            from app.core.db import kv_set
            if kv_set("portfolio", data):
                return
        except Exception:
            pass
    # Fallback: JSON file (or explicit path, used by tests).
    p = path or _PATH
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        logger.debug("save_portfolio failed: %s", exc)


def load_portfolio(path: Optional[Path] = None) -> Portfolio:
    """Load a portfolio from SQLite (JSON fallback), or a fresh one."""
    data = None
    if path is None:
        try:
            from app.core.db import kv_get
            data = kv_get("portfolio", None)
        except Exception:
            data = None
    if data is None:
        p = path or _PATH
        try:
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            logger.debug("load_portfolio json failed (%s)", exc)
            data = None
    if not data:
        return Portfolio()
    try:
        portfolio = Portfolio(cash=data.get("starting_cash"))
        portfolio.cash = float(data.get("cash", portfolio.starting_cash))
        portfolio.realised_pnl = float(data.get("realised_pnl", 0.0))
        for pos in data.get("positions", []):
            portfolio.positions[pos["symbol"]] = Position(
                symbol=pos["symbol"], quantity=int(pos["quantity"]),
                avg_cost=float(pos["avg_cost"]))
        for o in data.get("orders", []):
            try:
                portfolio.orders.append(Order(
                    id=o["id"], symbol=o["symbol"], side=OrderSide(o["side"]),
                    quantity=int(o["quantity"]), status=OrderStatus(o["status"]),
                    order_type=OrderType(o.get("order_type", "market")),
                    product=ProductType(o.get("product", "cnc")),
                    limit_price=float(o.get("limit_price", 0)),
                    trigger_price=float(o.get("trigger_price", 0)),
                    requested_price=float(o.get("requested_price", 0)),
                    fill_price=float(o.get("fill_price", 0)),
                    commission=float(o.get("commission", 0)),
                    realised_pnl=float(o.get("realised_pnl", 0)),
                    reason=o.get("reason", ""), timestamp=float(o.get("timestamp", 0))))
            except Exception:
                continue
        # Rebuild the resting-order list from any PENDING / TRIGGER_PENDING orders.
        portfolio.pending = [o for o in portfolio.orders
                             if o.status in (OrderStatus.PENDING,
                                             OrderStatus.TRIGGER_PENDING)]
        return portfolio
    except Exception as exc:  # noqa: BLE001
        logger.debug("load_portfolio parse failed (%s); starting fresh", exc)
        return Portfolio()
