"""
Tests for SQLite persistence, worker-pool scaling, regulatory feed merge, and
VADER-blended sentiment. Network-free (mocked).
"""
import pytest


# ── SQLite persistence ───────────────────────────────────────────────────────

def test_sqlite_kv_round_trip(tmp_path, monkeypatch):
    import app.core.db as db
    monkeypatch.setattr(db, "_DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(db, "_conn", None)
    assert db.kv_set("k", {"a": 1, "b": [2, 3]})
    assert db.kv_get("k") == {"a": 1, "b": [2, 3]}
    assert db.kv_get("missing", "default") == "default"


def test_portfolio_persists_via_sqlite(tmp_path, monkeypatch):
    import app.core.db as db
    monkeypatch.setattr(db, "_DB_PATH", tmp_path / "pf.db")
    monkeypatch.setattr(db, "_conn", None)
    from app.paper.engine import Portfolio
    from app.paper.persistence import load_portfolio, save_portfolio
    pf = Portfolio(cash=500_000)
    pf.apply_buy("TCS", 10, 4000.0, 12.0)
    save_portfolio(pf)                      # path=None -> SQLite
    loaded = load_portfolio()               # path=None -> SQLite
    assert loaded.positions["TCS"].quantity == 10
    assert abs(loaded.cash - pf.cash) < 0.01


# ── Worker pool ──────────────────────────────────────────────────────────────

def test_pool_grows_with_hired_scan_bots(monkeypatch):
    from app.agents import registry_status as rs
    from app.agents.worker_pool import _BASE_WORKERS, WorkerPool
    rs.reset_hired()
    pool = WorkerPool()
    assert pool.size == _BASE_WORKERS
    rs.hire("CandleBot")   # scan bot -> adds a worker
    rs.hire("CandleBot")
    assert pool.size == _BASE_WORKERS + 2
    rs.reset_hired()


def test_pool_ignores_non_scan_bots(monkeypatch):
    from app.agents import registry_status as rs
    from app.agents.worker_pool import _BASE_WORKERS, WorkerPool
    rs.reset_hired()
    pool = WorkerPool()
    rs.hire("JudgeBot")    # adjudication bot -> no extra worker
    assert pool.size == _BASE_WORKERS
    rs.reset_hired()


def test_pool_map_scan_runs_all(monkeypatch):
    from app.agents import registry_status as rs
    from app.agents.worker_pool import WorkerPool
    rs.reset_hired()
    pool = WorkerPool()
    pairs = pool.map_scan(lambda x: x * 2, [1, 2, 3, 4])
    results = {it: res for it, res in pairs}
    assert results == {1: 2, 2: 4, 3: 6, 4: 8}


# ── Regulatory feed merge ────────────────────────────────────────────────────

async def test_news_engine_merges_regulatory(monkeypatch):
    from app.news import engine as eng
    from app.news.sources import NewsFeed, NewsItem

    def fake_rss(symbol, limit=15, timeout_s=10.0):
        return NewsFeed(symbol=symbol, items=[
            NewsItem(title="Company shares gain on strong demand")])

    def fake_reg(symbol, limit=10, timeout_s=10.0):
        return NewsFeed(symbol=symbol, source="regulatory", items=[
            NewsItem(title="SEBI approval granted for merger", source="SEBI")])

    monkeypatch.setattr(eng, "fetch_rss", fake_rss)
    import app.news.regulatory as reg
    monkeypatch.setattr(reg, "fetch_regulatory", fake_reg)

    r = await eng.NewsEngine(ttl_s=0).analyse("TEST")
    assert r.ok
    assert r.regulatory_count == 1
    assert r.headline_count == 2


# ── VADER-blended sentiment ──────────────────────────────────────────────────

def test_sentiment_backend_reported():
    from app.news.sentiment import sentiment_backend
    # VADER was installed in this environment.
    assert sentiment_backend() in ("vader+lexicon", "lexicon")


def test_vader_catches_tone_without_finance_words():
    from app.news.sentiment import score_headline, sentiment_backend
    s = score_headline("This is wonderful excellent fantastic news for investors")
    if sentiment_backend() == "vader+lexicon":
        assert s.score > 0   # VADER catches positive tone even w/o finance lexicon
