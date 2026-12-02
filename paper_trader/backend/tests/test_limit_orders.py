"""
Tests for limit-order semantics + order-type handling in the paper engine.
Live price is monkeypatched -- no network.
"""
import pytest

from app.paper.engine import (
    OrderSide, OrderStatus, OrderType, PaperTradingEngine, Portfolio,
)


def _engine(price, monkeypatch):
    async def fake_price(self, symbol):
        return price[0]  # mutable holder so tests can change it
    monkeypatch.setattr(PaperTradingEngine, "_live_price", fake_price)
    return PaperTradingEngine(Portfolio(cash=1_000_000))


async def test_market_order_fills_now(monkeypatch):
    price = [100.0]
    eng = _engine(price, monkeypatch)
    o = await eng.place_order("X", OrderSide.BUY, 10, OrderType.MARKET)
    assert o.status == OrderStatus.FILLED
    assert o.order_type == OrderType.MARKET


async def test_buy_limit_below_price_rests(monkeypatch):
    price = [100.0]
    eng = _engine(price, monkeypatch)
    o = await eng.place_order("X", OrderSide.BUY, 10, OrderType.LIMIT, 95.0)
    assert o.status == OrderStatus.PENDING
    assert len(eng.portfolio.pending) == 1


async def test_buy_limit_marketable_fills_now(monkeypatch):
    price = [100.0]
    eng = _engine(price, monkeypatch)
    # Buy limit at 105 when price is 100 -> immediately marketable.
    o = await eng.place_order("X", OrderSide.BUY, 10, OrderType.LIMIT, 105.0)
    assert o.status == OrderStatus.FILLED


async def test_pending_fills_when_price_crosses(monkeypatch):
    price = [100.0]
    eng = _engine(price, monkeypatch)
    await eng.place_order("X", OrderSide.BUY, 10, OrderType.LIMIT, 95.0)
    # Price has not crossed yet.
    assert await eng.check_pending() == []
    # Price drops to 94 -> buy limit at 95 should fill.
    price[0] = 94.0
    filled = await eng.check_pending()
    assert len(filled) == 1
    assert filled[0].status == OrderStatus.FILLED
    assert eng.portfolio.pending == []
    assert eng.portfolio.positions["X"].quantity == 10


async def test_sell_limit_rests_and_fills_on_rise(monkeypatch):
    price = [100.0]
    eng = _engine(price, monkeypatch)
    # First acquire a position.
    await eng.place_order("X", OrderSide.BUY, 10, OrderType.MARKET)
    # Sell limit at 110 while price is 100 -> rests.
    o = await eng.place_order("X", OrderSide.SELL, 10, OrderType.LIMIT, 110.0)
    assert o.status == OrderStatus.PENDING
    price[0] = 111.0
    filled = await eng.check_pending()
    assert len(filled) == 1
    assert eng.portfolio.positions["X"].quantity == 0


async def test_cancel_pending(monkeypatch):
    price = [100.0]
    eng = _engine(price, monkeypatch)
    o = await eng.place_order("X", OrderSide.BUY, 10, OrderType.LIMIT, 90.0)
    assert eng.cancel_order(o.id) is True
    assert eng.portfolio.pending == []
    assert o.status == OrderStatus.CANCELLED
    # Cancelling an unknown id returns False.
    assert eng.cancel_order("nope") is False


async def test_sl_m_sell_rests_then_triggers_on_fall(monkeypatch):
    price = [100.0]
    eng = _engine(price, monkeypatch)
    await eng.place_order("X", OrderSide.BUY, 10, OrderType.MARKET)  # hold position
    # Stop-loss market SELL with trigger 95: rests while price is 100.
    o = await eng.place_order("X", OrderSide.SELL, 10, OrderType.SL_M,
                              trigger_price=95.0)
    assert o.status == OrderStatus.TRIGGER_PENDING
    assert await eng.check_pending() == []     # not triggered at 100
    price[0] = 94.0                             # price falls through the stop
    actioned = await eng.check_pending()
    assert len(actioned) == 1
    assert eng.portfolio.positions["X"].quantity == 0  # stopped out


async def test_sl_l_converts_to_limit_on_trigger(monkeypatch):
    price = [100.0]
    eng = _engine(price, monkeypatch)
    await eng.place_order("X", OrderSide.BUY, 10, OrderType.MARKET)
    o = await eng.place_order("X", OrderSide.SELL, 10, OrderType.SL_L,
                              limit_price=94.0, trigger_price=95.0)
    assert o.status == OrderStatus.TRIGGER_PENDING
    price[0] = 94.5          # crosses trigger -> becomes a resting LIMIT @94
    await eng.check_pending()
    assert o.order_type == OrderType.LIMIT
    assert o.status == OrderStatus.PENDING
    # At 94.5 the sell-limit @94 is marketable (price >= limit) -> next pass fills.
    actioned = await eng.check_pending()
    assert any(x.status == OrderStatus.FILLED for x in actioned)


async def test_product_type_recorded(monkeypatch):
    price = [100.0]
    eng = _engine(price, monkeypatch)
    from app.paper.engine import ProductType
    o = await eng.place_order("X", OrderSide.BUY, 5, OrderType.MARKET,
                              product=ProductType.MIS)
    assert o.product == ProductType.MIS
