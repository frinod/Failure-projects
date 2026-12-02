"""
Tests for the market-intelligence module (movers + heatmap). Uses a fake data
service so no network is hit.
"""
import pytest

from app.connectors.base import Quote


class _FakeDS:
    def __init__(self, data):
        self._data = data  # {symbol: (price, change_pct, volume)}
    async def get_quote(self, symbol, source=None):
        if symbol not in self._data:
            return Quote(symbol=symbol, price=0.0, error="no")
        p, c, v = self._data[symbol]
        return Quote(symbol=symbol, price=p, previous_close=p / (1 + c / 100),
                     volume=v, source="fake")


@pytest.fixture
def fake_ds(monkeypatch):
    data = {
        "RELIANCE": (1300, 2.5, 1000), "TCS": (4000, -1.2, 500),
        "INFY": (1500, 3.1, 2000), "HDFCBANK": (1600, -0.5, 1500),
        "ICICIBANK": (1100, 1.8, 800), "SBIN": (820, -2.1, 3000),
        "ITC": (470, 0.3, 1200), "LT": (3600, 1.1, 400),
        "AXISBANK": (1150, -0.8, 600), "HINDUNILVR": (2400, 0.9, 300),
    }
    import app.api.market_intel as mi
    monkeypatch.setattr(mi, "get_data_service", lambda: _FakeDS(data))
    return data


async def test_movers_gainers_losers(fake_ds):
    from app.api.market_intel import get_movers
    m = await get_movers(top=3)
    assert len(m["gainers"]) == 3
    assert m["gainers"][0]["symbol"] == "INFY"      # +3.1% highest
    assert m["losers"][0]["symbol"] == "SBIN"       # -2.1% lowest
    assert m["most_active"][0]["symbol"] == "SBIN"  # volume 3000 highest


async def test_heatmap_sectors(fake_ds):
    from app.api.market_intel import get_heatmap
    h = await get_heatmap()
    sectors = {s["sector"] for s in h["sectors"]}
    assert "Banking" in sectors and "IT" in sectors
    # Each sector avg should be the mean of its members' change%.
    banking = next(s for s in h["sectors"] if s["sector"] == "Banking")
    assert banking["count"] >= 2
