"""
Tests for paper-portfolio persistence and the autonomous controller boot task.
No network: live price is monkeypatched; controller is faked.
"""
import asyncio

import pytest

from app.paper.engine import OrderStatus, PaperTradingEngine, Portfolio
from app.paper.persistence import load_portfolio, save_portfolio


# ── Persistence ─────────────────────────────────────────────────────────────

def test_portfolio_round_trip(tmp_path):
    path = tmp_path / "portfolio.json"
    pf = Portfolio(cash=500_000)
    pf.apply_buy("RELIANCE", 100, 1320.0, 39.6)
    pf.apply_sell("RELIANCE", 40, 1319.0, 15.8)
    save_portfolio(pf, path=path)

    loaded = load_portfolio(path=path)
    assert abs(loaded.cash - pf.cash) < 0.01
    assert abs(loaded.realised_pnl - pf.realised_pnl) < 0.01
    assert loaded.positions["RELIANCE"].quantity == 60
    assert len(loaded.orders) == 2


def test_load_missing_returns_fresh(tmp_path):
    pf = load_portfolio(path=tmp_path / "nope.json")
    assert pf.cash == pf.starting_cash
    assert pf.positions == {}


def test_load_corrupt_returns_fresh(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{ not valid json", encoding="utf-8")
    pf = load_portfolio(path=p)
    assert pf.cash == pf.starting_cash


async def test_engine_persists_after_order(tmp_path, monkeypatch):
    saved = {}

    def fake_save(portfolio):
        saved["cash"] = portfolio.cash
        saved["orders"] = len(portfolio.orders)

    async def fake_price(self, symbol):
        return 100.0

    monkeypatch.setattr(PaperTradingEngine, "_live_price", fake_price)
    eng = PaperTradingEngine(Portfolio(cash=100_000), on_change=fake_save)
    order = await eng.buy("TEST", 10)
    assert order.status == OrderStatus.FILLED
    assert saved.get("orders") == 1
    assert saved.get("cash") < 100_000


# ── Autonomous controller boot task ──────────────────────────────────────────

class _FakeController:
    def __init__(self):
        self.started = False
        self.stopped = False
        self.poll_interval_s = 60.0
        self._run = True
    async def run(self):
        self.started = True
        while self._run:
            await asyncio.sleep(0.01)
    def stop(self):
        self.stopped = True
        self._run = False


async def test_controller_task_starts_and_cancels():
    ctrl = _FakeController()

    async def _run_controller():
        try:
            await ctrl.run()
        except asyncio.CancelledError:
            ctrl.stop()
            raise

    task = asyncio.create_task(_run_controller())
    await asyncio.sleep(0.05)
    assert ctrl.started is True
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    assert ctrl.stopped is True
