"""
app/agents/pipeline.py
======================
build_bundle() -- gather data and run the analysis engines once, producing an
AnalysisBundle that all agents share. This is the single place that fetches
data and computes TA + quant, so the agents stay pure consumers.

run_validators() runs the audit bots and returns their reports.
"""
from __future__ import annotations

from typing import List, Optional

from app.agents.base import AgentReport, AnalysisBundle
from app.agents.validators import (
    DataQualityValidator,
    QuantValidator,
    TechnicalValidator,
)
from app.analysis.quant import montecarlo as mc
from app.analysis.quant import risk as riskmod
from app.analysis.technical.engine import TechnicalAnalysisEngine
from app.connectors.registry import get_data_service


async def build_bundle(
    symbol: str,
    interval: str = "5m",
    mc_horizon: int = 30,
    mc_paths: int = 2000,
    risk_budget: float = 10_000.0,
    include_fundamentals: bool = False,
    include_news: bool = False,
) -> AnalysisBundle:
    """
    Fetch quote + candles, run TA + Monte Carlo + risk, and package an
    AnalysisBundle. Proposed trade levels are derived from ATR when available.
    """
    ds = get_data_service()
    from app.agents.activity import record
    quote = await ds.get_quote(symbol)
    intraday = await ds.get_candles(symbol, interval=interval, lookback="5d")
    daily = await ds.get_candles(symbol, interval="1d", lookback="1y")

    bundle = AnalysisBundle(symbol=symbol, quote=quote,
                            daily=daily, intraday=intraday)

    # Technical analysis on the intraday series (fall back to daily).
    ta_series = intraday if (intraday and intraday.ok) else daily
    if ta_series and ta_series.ok:
        record("technical", "analyzing")   # ChartBot + CandleBot
        bundle.ta = TechnicalAnalysisEngine().analyse(ta_series)
        record("technical", "idle")

    # Derive trade levels using the Time Machine's learned ATR multipliers
    # (closes the self-learning loop). Falls back to defaults if none learned.
    from app.market.optimizer import load_params
    opt = load_params()
    last = bundle.ta.last_price if (bundle.ta and bundle.ta.ok) else (
        quote.price if quote.ok else 0.0)
    if last > 0:
        atr = bundle.ta.atr if (bundle.ta and bundle.ta.atr) else last * 0.01
        bundle.entry = round(last, 4)
        bundle.stop = round(last - opt.atr_stop * atr, 4)
        bundle.target = round(last + opt.atr_target * atr, 4)
        bundle.metadata["optimized_params"] = {
            "min_score": opt.min_score, "atr_stop": opt.atr_stop,
            "atr_target": opt.atr_target, "source": opt.note,
        }

    # Monte Carlo + risk on daily closes (more stable distribution).
    if daily and daily.ok and last > 0:
        record("quant", "analyzing")   # QuantBot
        bundle.montecarlo = mc.simulate(
            daily.closes, symbol=symbol, horizon=mc_horizon, paths=mc_paths,
            target=bundle.target, stop=bundle.stop, seed=None)
        bundle.risk = riskmod.assess(
            bundle.entry, bundle.target, bundle.stop, daily.closes,
            risk_budget=risk_budget)
        record("quant", "idle")

    # Fundamentals (optional; yfinance .info is slow, so off by default).
    if include_fundamentals:
        from app.analysis.fundamental.engine import FundamentalEngine
        bundle.fundamental = await FundamentalEngine().analyse(symbol)

    # News sentiment (optional; network fetch, weak signal).
    if include_news:
        record("news", "analyzing")   # NewsBot
        from app.news.engine import get_news_engine
        bundle.news = await get_news_engine().analyse(symbol)
        record("news", "idle")

    return bundle


async def run_validators(bundle: AnalysisBundle) -> List[AgentReport]:
    """Run all audit bots over the bundle and return their reports."""
    validators = [DataQualityValidator(), TechnicalValidator(), QuantValidator()]
    reports = []
    for v in validators:
        reports.append(await v.run(bundle))
    return reports
