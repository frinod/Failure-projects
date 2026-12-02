# Paper Trader — Real-Time Multi-Agent AI Paper Trading & Analytics Platform

A professional paper-trading platform with pluggable market-data connectors,
technical / fundamental / quant analysis engines, a multi-agent validation and
debate system (Bull / Bear / Boss-Judge), a paper-trading engine, and
backtesting.

## Honest design principles

This platform is built to be useful and truthful, not to make impossible
promises:

- **Near-real-time data, not literal zero-delay.** Free/open sources (Yahoo
  Finance, public NSE endpoints) are delayed or near-real-time. True
  tick-by-tick feeds require a paid exchange or broker API. The connector
  layer is pluggable so you can add a broker feed later without touching the
  rest of the system.
- **Probability-weighted forecasts, not 100% accuracy.** Markets are
  stochastic. Every forecast carries an honest confidence score and is
  validated by backtesting. No output ever claims certainty. All financial
  language uses "Model indicates…" phrasing.
- **Every calculation is auditable.** Validation agents cross-check each
  technical, fundamental, and quant computation before a forecast is issued.

## Architecture

```
backend/app/
  core/         config, logging, event bus
  connectors/   pluggable market-data connectors (Yahoo, NSE, broker...)
  data/         ingestion, historical store, caching
  skills/       trader skills: order lifecycle + execution
  analysis/
    technical/  candlesticks, patterns, indicators, price action
    fundamental/ ratios, statements, valuation
    quant/      risk models, Monte Carlo, probability
  agents/
    base.py     agent contract
    validators/ audit bots per calculation type
    screening/  bull/bear screeners
    debate/     Bull / Bear / Boss-Judge protocol
    monitor/    continuous monitoring loop
  forecast/     prediction engine combining agent proofs
  backtest/     backtesting + paper-trade simulation
  paper/        paper trading engine (portfolio, fills, P&L)
  api/          FastAPI routes + websocket
```

## Quick start

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
python -m uvicorn app.api.main:app --reload --port 8010
```

Then open http://localhost:8010/docs for the interactive API.

## Status

Vertical slice (live quote → TA → debate → paper trade) is the first
milestone. Engines are extended incrementally from there.

## Disclaimer

This is a paper-trading and research tool. It is not financial advice. Do not
make real-money decisions based solely on its output.
