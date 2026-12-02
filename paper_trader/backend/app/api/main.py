"""
app/api/main.py
===============
FastAPI application wiring the full vertical slice.

Endpoints
---------
  GET  /health                 service status
  GET  /quote/{symbol}         live (near-real-time) quote
  GET  /analyze/{symbol}       full analysis: TA + quant + validators + screen
  GET  /debate/{symbol}        Bull/Bear/Boss-Judge ruling
  POST /paper/order            place a paper buy/sell order
  GET  /paper/portfolio        current paper portfolio snapshot

Honesty: quotes carry a delay_seconds field; nothing claims zero latency or
guaranteed accuracy. Analysis language is "Model indicates...".
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.agents.debate import DebateOrchestrator
from app.agents.debate.three_tier import ThreeTierDebateOrchestrator
from app.agents.pipeline import build_bundle, run_validators
from app.agents.screening import BullBearScreener
from app.connectors.registry import get_data_service
from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.paper.engine import get_paper_engine
from app.api.learning import router as learning_router
from app.api.universe import router as universe_router

logger = get_logger("api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio

    configure_logging()
    settings = get_settings()
    logger.info("%s v%s starting (exchange=%s)",
                settings.app_name, settings.version, settings.default_exchange)

    # Autonomy: launch the monitoring state machine as a background task.
    # It live-scans during market hours and runs the Time Machine when closed.
    # Never blocks startup; failures are logged, not fatal.
    controller_task = None
    if settings.autostart_controller:
        from app.market.controller import get_controller
        controller = get_controller()
        controller.poll_interval_s = settings.controller_poll_s

        async def _run_controller():
            try:
                await controller.run()
            except asyncio.CancelledError:
                controller.stop()
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("controller loop ended: %s", exc)

        controller_task = asyncio.create_task(_run_controller())
        logger.info("autonomous controller started (poll %.0fs)", settings.controller_poll_s)

    # Bounded auto-enrich: populate the universe dashboard counts (cap tier,
    # liquidity, tradeability, penny) by enriching a batch with live prices.
    # Background + bounded (not all 13k) so it never blocks startup or blows
    # through rate limits. Gated by PT_AUTO_ENRICH (default on).
    enrich_task = None
    if settings.auto_enrich:
        async def _auto_enrich():
            try:
                await asyncio.sleep(3)  # let startup settle
                from app.universe.enricher import enrich_batch
                from app.universe.loader import get_registry
                reg = get_registry()
                await reg.ensure_loaded()
                enriched = await enrich_batch(reg.all(),
                                              max_stocks=settings.auto_enrich_count,
                                              fast=True)
                for s in enriched:
                    reg.update(s)
                logger.info("auto-enriched %d universe stocks", len(enriched))
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("auto-enrich ended: %s", exc)
        enrich_task = asyncio.create_task(_auto_enrich())

    yield

    for t in (controller_task, enrich_task):
        if t is not None:
            t.cancel()
            try:
                await t
            except (asyncio.CancelledError, Exception):
                pass
    logger.info("shutting down")


app = FastAPI(title="Paper Trader", version=get_settings().version, lifespan=lifespan)
app.include_router(learning_router)
app.include_router(universe_router)

_FRONTEND = Path(__file__).resolve().parents[3] / "frontend" / "index.html"


@app.get("/", include_in_schema=False)
async def ui():
    """Serve the dual-view (Professional + Virtual HQ) single-page UI."""
    if _FRONTEND.exists():
        return FileResponse(str(_FRONTEND))
    return {"error": "frontend not found", "expected": str(_FRONTEND)}


# ── Models ────────────────────────────────────────────────────────────────

class OrderRequest(BaseModel):
    symbol: str = Field(..., examples=["RELIANCE"])
    side: str = Field(..., pattern="^(buy|sell)$")
    quantity: int = Field(..., gt=0)
    order_type: str = Field("market", pattern="^(market|limit|sl_m|sl_l)$")
    limit_price: float = Field(0.0, ge=0)
    trigger_price: float = Field(0.0, ge=0)
    product: str = Field("cnc", pattern="^(cnc|mis)$")


# ── Routes ──────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    s = get_settings()
    return {"status": "ok", "app": s.app_name, "version": s.version,
            "connectors": get_data_service().connectors(),
            "disclaimer": "Paper-trading research tool. Not financial advice. "
                          "Data is near-real-time (free sources), not zero-delay. "
                          "Forecasts are probability-weighted, not guarantees."}


@app.get("/quote/{symbol}")
async def quote(symbol: str):
    q = await get_data_service().get_quote(symbol)
    return q.to_dict()


@app.get("/analyze/{symbol}")
async def analyze(symbol: str, interval: str = "5m", fundamentals: bool = False,
                  news: bool = False):
    bundle = await build_bundle(symbol, interval=interval,
                                include_fundamentals=fundamentals,
                                include_news=news)
    validators = await run_validators(bundle)
    screen = await BullBearScreener().run(bundle)
    return {
        "symbol": symbol,
        "quote": bundle.quote.to_dict() if bundle.quote else None,
        "trade_levels": {"entry": bundle.entry, "stop": bundle.stop,
                         "target": bundle.target},
        "technical": bundle.ta.to_dict() if bundle.ta else None,
        "montecarlo": bundle.montecarlo.to_dict() if bundle.montecarlo else None,
        "risk": bundle.risk.to_dict() if bundle.risk else None,
        "fundamental": bundle.fundamental.to_dict() if bundle.fundamental else None,
        "news": bundle.news.to_dict() if bundle.news else None,
        "validators": [r.to_dict() for r in validators],
        "screen": screen.data.get("screen"),
    }


@app.get("/news/{symbol}")
async def news_route(symbol: str):
    """Aggregated headline sentiment (weak signal) for a symbol."""
    from app.news.engine import get_news_engine
    result = await get_news_engine().analyse(symbol)
    return result.to_dict()


@app.get("/fundamentals/{symbol}")
async def fundamentals(symbol: str):
    """Fundamental quality/value assessment (PE, PB, ROE, margins, D/E, growth)."""
    from app.analysis.fundamental.engine import FundamentalEngine
    result = await FundamentalEngine().analyse(symbol)
    return result.to_dict()


@app.get("/debate/{symbol}")
async def debate(symbol: str, interval: str = "5m"):
    bundle = await build_bundle(symbol, interval=interval)
    result = await DebateOrchestrator().run(bundle)
    return result.to_dict()


@app.get("/debate3/{symbol}")
async def debate_three_tier(symbol: str, interval: str = "5m",
                            fundamentals: bool = True):
    """
    Three-tier debate: independent TA / Fundamental / Quant debates,
    then a Master Bull vs Bear vs Boss Judge final decision.
    """
    bundle = await build_bundle(symbol, interval=interval,
                                include_fundamentals=fundamentals)
    result = await ThreeTierDebateOrchestrator().run(
        bundle, include_fundamentals=fundamentals)
    return result.to_dict()


@app.post("/paper/order")
async def paper_order(req: OrderRequest):
    from app.paper.engine import OrderSide, OrderType, ProductType
    engine = get_paper_engine()
    order = await engine.place_order(
        req.symbol,
        OrderSide(req.side),
        req.quantity,
        order_type=OrderType(req.order_type),
        limit_price=req.limit_price,
        trigger_price=req.trigger_price,
        product=ProductType(req.product),
    )
    return order.to_dict()


@app.get("/paper/portfolio")
async def paper_portfolio():
    engine = get_paper_engine()
    await engine.check_pending()   # fill any resting limits that now cross
    return await engine.portfolio_snapshot()


@app.get("/paper/positions")
async def paper_positions():
    """Open positions marked to the live price (for the terminal positions grid)."""
    engine = get_paper_engine()
    await engine.check_pending()
    snap = await engine.portfolio_snapshot()
    return {"positions": snap.get("positions", []),
            "equity": snap.get("equity"), "cash": snap.get("cash"),
            "realised_pnl": snap.get("realised_pnl")}


@app.get("/paper/orders")
async def paper_orders():
    """Full order history + resting (pending) limit orders."""
    pf = get_paper_engine().portfolio
    return {"orders": [o.to_dict() for o in reversed(pf.orders)],
            "pending": [o.to_dict() for o in pf.pending]}


class CancelRequest(BaseModel):
    order_id: str


@app.post("/paper/cancel")
async def paper_cancel(req: CancelRequest):
    ok = get_paper_engine().cancel_order(req.order_id)
    return {"cancelled": ok, "order_id": req.order_id}


@app.get("/chart/{symbol}")
async def chart(symbol: str, interval: str = "5m", lookback: str = "5d"):
    """OHLCV candles for the terminal price chart."""
    series = await get_data_service().get_candles(symbol, interval=interval,
                                                  lookback=lookback)
    if not series.ok:
        return {"symbol": symbol, "error": series.error or "no_data", "candles": []}
    # Cap to the last 300 candles for a snappy chart.
    candles = [c.to_dict() for c in series.candles[-300:]]
    return {"symbol": symbol, "interval": interval, "candles": candles}


# ── Market intelligence (real data) ─────────────────────────────────────────

@app.get("/market/indices")
async def market_indices():
    """Live (delayed) index values: NIFTY 50, SENSEX, BANK NIFTY, VIX, etc."""
    from app.api.market_intel import get_indices
    return await get_indices()


@app.get("/market/movers")
async def market_movers(top: int = 5):
    """Top gainers / losers / most-active from the configured universe."""
    from app.api.market_intel import get_movers
    return await get_movers(top=top)


@app.get("/market/heatmap")
async def market_heatmap():
    """Sector-wise performance heatmap across the universe."""
    from app.api.market_intel import get_heatmap
    return await get_heatmap()


@app.get("/stock/{symbol}")
async def stock_detail(symbol: str):
    """
    Stock detail / quote page: quote + OHLC + technicals + fundamentals +
    recent candles, aggregated for a detail view.
    """
    from app.agents.pipeline import build_bundle
    bundle = await build_bundle(symbol, interval="5m", include_fundamentals=True)
    chart = await get_data_service().get_candles(symbol, interval="1d", lookback="3mo")
    return {
        "symbol": symbol,
        "quote": bundle.quote.to_dict() if bundle.quote else None,
        "technical": bundle.ta.to_dict() if bundle.ta else None,
        "fundamental": bundle.fundamental.to_dict() if bundle.fundamental else None,
        "trade_levels": {"entry": bundle.entry, "stop": bundle.stop,
                         "target": bundle.target},
        "daily_candles": [c.to_dict() for c in (chart.candles[-90:] if chart.ok else [])],
    }


@app.get("/simulator", include_in_schema=False)
async def simulator():
    """Serve the clearly-labeled SYNTHETIC exchange simulator (not real data)."""
    sim = Path(__file__).resolve().parents[3] / "frontend" / "simulator.html"
    if sim.exists():
        return FileResponse(str(sim))
    return {"error": "simulator not found"}


# Stock-universe routes are provided by app/api/universe.py (universe_router,
# included above). See /universe/stats, /universe/stocks, /universe/stock/{sym},
# /universe/scan, /universe/scan/{bullish,bearish,unusual-volume,breakouts}.


@app.get("/backtest/{symbol}")
async def backtest(symbol: str, interval: str = "1d", lookback: str = "2y",
                   max_hold_bars: int = 20, min_score: float = 0.25,
                   include_trades: bool = False):
    """
    Walk-forward backtest of the TA-signal strategy over historical candles.

    No look-ahead: at each bar the strategy sees only prior data. Entry fills
    at the next bar's open; stop/target/time exits with commission + slippage.
    Returns honest performance metrics (win rate, return, drawdown, profit
    factor, Sharpe). Historical results are not a guarantee of future results.
    """
    from app.backtest.engine import BacktestEngine
    from app.backtest.strategies import TASignalStrategy

    series = await get_data_service().get_candles(symbol, interval=interval,
                                                  lookback=lookback)
    if not series.ok:
        return {"symbol": symbol, "error": series.error or "no_data"}
    engine = BacktestEngine(max_hold_bars=max_hold_bars)
    result = engine.run(series, TASignalStrategy(min_score=min_score))
    return result.to_dict(include_trades=include_trades)


@app.get("/market/status")
async def market_status():
    """Current market state (open/closed/weekend/holiday) + next open (IST)."""
    from app.market.clock import get_clock
    return get_clock().status().to_dict()


@app.get("/market/params")
async def market_params():
    """The current optimized strategy params from the last Time Machine run."""
    from app.market.optimizer import load_params
    return load_params().to_dict()


@app.post("/market/optimize")
async def market_optimize(lookback: str = "2y"):
    """
    Manually trigger the Time Machine offline optimizer now (what the state
    machine runs automatically when the market is closed).
    """
    from app.market.optimizer import get_time_machine
    params = await get_time_machine().optimize(lookback=lookback)
    return params.to_dict()


@app.get("/market/controller")
async def market_controller():
    """Current state-controller status (mode + live watchlist, if any)."""
    from app.market.controller import get_controller
    return get_controller().status.to_dict()


@app.post("/stream/start")
async def stream_start():
    """
    Start the Angel One WebSocket tick stream (near-zero-delay live prices).
    Only pushes data during market hours; on weekends it connects but is quiet.
    """
    from app.connectors.angel_ws import get_tick_stream
    stream = get_tick_stream()
    ok = await stream.start()
    return {"started": ok, "status": stream.status()}


@app.get("/stream/status")
async def stream_status():
    """WebSocket tick-stream status + latest ticks in the store."""
    from app.connectors.angel_ws import get_tick_stream
    from app.connectors.tick_store import get_tick_store
    stream = get_tick_stream()
    ticks = {s: t.to_dict() for s, t in get_tick_store().all().items()}
    return {"status": stream.status(), "ticks": ticks}


@app.post("/stream/stop")
async def stream_stop():
    from app.connectors.angel_ws import get_tick_stream
    get_tick_stream().stop()
    return {"stopped": True}


@app.get("/agents/status")
async def agents_status():
    """Named-bot org snapshot (ChartBot, CandleBot, QuantBot, NewsBot, BullBot,
    BearBot, JudgeBot) with live statuses + data-flow edges for the UI."""
    from app.agents.registry_status import get_agent_status
    from app.agents.worker_pool import get_worker_pool
    from app.market.controller import get_controller
    mode = get_controller().status.mode
    snap = get_agent_status(controller_mode=mode)
    snap["worker_pool"] = get_worker_pool().status()
    return snap


@app.post("/agents/scan")
async def agents_scan():
    """
    Run a REAL concurrent screen of the whole universe across the worker pool
    (more hired scan bots = more parallel workers). Returns a ranked watchlist.
    """
    import asyncio

    from app.agents.pipeline import build_bundle
    from app.agents.screening import BullBearScreener
    from app.agents.worker_pool import get_worker_pool
    from app.core.config import get_settings

    symbols = get_settings().universe
    pool = get_worker_pool()

    def _scan_one(sym):
        # Each worker runs its own event loop for the async pipeline.
        async def _run():
            bundle = await build_bundle(sym, interval="5m")
            report = await BullBearScreener().run(bundle)
            return report.data.get("screen")
        return asyncio.run(_run())

    pairs = await asyncio.to_thread(pool.map_scan, _scan_one, symbols)
    watchlist = [res for _sym, res in pairs if res]
    watchlist.sort(key=lambda s: s.get("opportunity_score", 0), reverse=True)
    return {"pool": pool.status(), "scanned": len(symbols), "watchlist": watchlist}


class HireRequest(BaseModel):
    bot: str = Field(..., examples=["CandleBot"])


@app.post("/agents/hire")
async def agents_hire(req: HireRequest):
    """
    Register an additional worker instance of a bot (e.g. a second CandleBot).
    Honest: bookkeeping only -- does not fork OS processes (see note in response).
    """
    from app.agents.registry_status import hire
    return hire(req.bot)
