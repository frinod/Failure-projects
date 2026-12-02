"""
Tests for the paper trading engine. A FakeConnector is injected into the
DataService singleton so no network is used and fills are deterministic.
"""
import pytest

from app.paper.engine import OrderStatus, PaperTradingEngine, Portfolio
from tests.conftest import FakeConnector


@pytest.fixture
def engine(monkeypatch):
    """PaperTradingEngine whose live price is a fixed 100.0 via FakeConnector."""
    fake = FakeConnector(price=100.0)

    async def fake_price(self, symbol):
        q = await fake.get_quote(symbol)
        return q.price if q.ok else None

    monkeypatch.setattr(PaperTradingEngine, "_live_price", fake_price)
    return PaperTradingEngine(Portfolio(cash=100_000))


async def test_buy_fills_and_debits_cash(engine):
    order = await engine.buy("TEST", 100)
    assert order.status == OrderStatus.FILLED
    assert order.fill_price >= 100.0  # slippage adds for buyer
    assert engine.portfolio.cash < 100_000


async def test_buy_rejected_insufficient_cash(engine):
    order = await engine.buy("TEST", 100_000)  # way over budget
    assert order.status == OrderStatus.REJECTED
    assert "insufficient cash" in order.reason


async def test_sell_computes_realised_pnl(engine):
    await engine.buy("TEST", 100)
    order = await engine.sell("TEST", 50)
    assert order.status == OrderStatus.FILLED
    # sold at ~same price; realised pnl is slightly negative from costs
    assert order.realised_pnl <= 0


async def test_oversell_rejected(engine):
    await engine.buy("TEST", 10)
    order = await engine.sell("TEST", 100)
    assert order.status == OrderStatus.REJECTED
    assert "insufficient shares" in order.reason


async def test_portfolio_snapshot_balances(engine):
    await engine.buy("TEST", 100)
    snap = await engine.portfolio_snapshot()
    # equity = cash + holdings, should be close to starting (minus costs)
    assert snap["equity"] == pytest.approx(snap["cash"] + snap["holdings_value"], abs=0.01)
    assert snap["equity"] < 100_000  # costs reduce equity slightly
    assert snap["positions"][0]["quantity"] == 100


async def test_zero_quantity_rejected(engine):
    order = await engine.buy("TEST", 0)
    assert order.status == OrderStatus.REJECTED
