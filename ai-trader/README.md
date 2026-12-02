# NEXUS Trader - AI-assisted paper trading for NSE/BSE (simulation only)

**Paper trading only. No real orders, no broker connection. Prices are SIMULATED until you plug in a licensed data feed.
Nothing here is investment advice.**

## Run
    pip install flask pandas numpy pytest
    python server.py            # http://127.0.0.1:8000   (trading terminal)
                                # http://127.0.0.1:8000/ai (AI Command Center)  and /flow (Market Flow visualization)
    python -m pytest            # 110 tests
Env: `PORT`, `TICK_SECONDS` (1 simulated minute per tick, default 1s), `HISTORY_BARS`, `ANTHROPIC_API_KEY` (optional narrator), `REAL_FEED=1` (use the real market clock for the market-open gate).

## What is built
| Area | Where |
|---|---|
| Trading terminal: candles/Heikin-Ashi/bars/line, SMA/EMA/VWAP/Bollinger/Supertrend/Ichimoku/Volume Profile/Pivots, RSI/MACD/ADX/ATR/Stoch/OBV panes, custom expression indicator (safe parser, no code execution), drawing tools, order ticket, watchlist | `static/index.html`, `engine/indicators.py`, `engine/exprlang.py` |
| Paper broker: market/limit, MIS/CNC, long/short, stop/target/trailing, slippage, Indian cost model, risk limits, daily-loss halt, duplicate protection, SQLite persistence | `engine/paper.py`, `engine/costs.py` |
| Market status (pre-open/open/post-close/closed, holidays file) and session-structured simulated feed | `engine/market.py` |
| Technical, Fundamental, Quantitative engines, each with Bull / Bear / Judge; Judge recomputes every cited number | `engine/analysis.py`, `engine/debate.py` |
| Master layer: Bull Claude vs Bear Claude vs Boss Judge, hard gates, only door to the broker | `engine/master.py` |
| Backtester (same broker, next-bar entries, no look-ahead, time-split train/validation/test, regimes, gap days) | `engine/backtest.py`, `engine/strategies.py` |
| Self-learning: journal, failure analysis (14 causes), strategy version registry, improvement pipeline, rollback, human-gated proposals, agent calibration | `engine/learning.py` |
| Weekend Time Machine: replay, failure analysis, improvement, live-version check, next-session report; daily/monthly reports | `engine/timemachine.py` |
| Wiring + dashboards (Committee, Self-Learning, Time Machine, Reports) | `engine/hub.py`, `server.py`, `static/ai.html` |

## How the safety rules work
* Auto paper-trading is **OFF** by default (toggle in the AI Command Center).
* An agent can never place an order; only `Orchestrator.execute` can, after the Boss Judge approves and the hard gates (market open, fresh data, R:R, no conflicting position, daily loss, broker risk limits) pass.
* Claims count only if the Judge can recompute them from the data. Wrong numbers become "IMPROVEMENT REQUIRED"; critical verified bear points reject the trade unless rebutted.
* Self-improvement changes **parameters only**. A candidate must beat the current version on validation by a margin that grows with the number of candidates tried, be stable across neighbouring parameters, regimes and gap days, and stay profitable on data never used in the search. Live results that fall significantly below what validation promised trigger automatic rollback. Anything involving code or rules becomes a **proposal** that a human must action; approving it in the UI only records the decision.
* The Time Machine runs only when the market is closed and never places orders.

## Honest limitations
1. **Data is synthetic.** Nothing learned here says anything about real markets. Edge-finding was tested only against data with a known injected edge (found) and with none (correctly declined).
2. **Fundamental engine abstains** until you supply real fundamentals (`FundamentalsStore`); placeholder values are labelled and ignored.
3. **Holiday calendar is empty.** Fill `data/holidays.json` from the official NSE circular.
4. **Strategies fire rarely** (a fresh signal on the last bar is required), so the live demo produces few trades; the learning loop needs hundreds of trades to say anything.
5. The `ClaudeNarrator` (plain-English briefings) is untested here (no API key/network); the decisions never depend on it.
6. Not implemented: multiple chart layouts, drawing-tool persistence beyond the browser, real-data connectors, any real order routing. Exchange rules, brokerage and tax rates change; verify `engine/costs.py` before trusting P&L.
7. Agents are deterministic, auditable programs, not LLMs arguing; the "Claude" in Bull/Bear Claude is a role name.
