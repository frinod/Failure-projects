# FREDASL AI Trades

A paper-trading website for the Indian stock market: every listed company from large caps down to penny stocks, live-style charts and fundamentals, an AI that screens them into Bull / Bear lists, trades a budget you set (paper money only), investigates every loss, and only changes itself when the evidence survives unseen data.

## Run
Python 3.10 or newer is needed, because the Claude library does not run on older versions.
```
py -3.10 -m venv .venv
.venv\Scripts\python -m pip install flask numpy pandas pytest requests pyotp logzero websocket-client smartapi-python anthropic
.venv\Scripts\python server.py --port 8000 --budget 3000     # open http://localhost:8000
.venv\Scripts\python -m pytest tests -q                      # full verification
```
Options: `--budget 10000`, `--interval 1.5` (seconds per 5-minute bar), `--seed N`, `--edge 0` (fair market, the default; `>0` plants a learnable edge to demonstrate the learning pipeline).

## Read this first - what is real and what is not
* **Prices and volumes are real Angel One data in normal use; fundamentals are unavailable.** The notes below describe the `--simulate` developer mode. The company list (2,645 named listed companies, 10,592 unnamed bonds/ETF scrips excluded) comes from your `paper_trader` universe file; sectors are verified only for ~100 well-known names, everything else is "Unclassified". Every fundamental is labelled with its source in the UI.
* **No system can guarantee profit.** On the default fair-random market the AI correctly finds almost nothing worth trading and sits in cash - that is the honest result, not a bug. The test-suite proves the data and backtester do not manufacture edge (see `tests/test_no_fake_edge.py`).
* To use real data, replace `fredasl/simworld.py` with a feed that provides the same arrays; the screener, committee, broker, learning and UI do not change.

## Real prices (read-only)
Press **Connect Angel One** on the **Real Prices** tab. The app loads about a year of real daily candles and 30 sessions of 5-minute candles for about 100 large NSE companies, then the AI analyses live quotes and paper trades on the real exchange clock. Paper trades and strategy versions are saved in `data/`, so they survive a restart; a position open during a restart is lost. Credentials are read from `angel.env` in this folder, or the file named by `ANGEL_ENV_FILE`; without either, the Jarvis backend `.env` is used. Real Account is locked: the project contains no real-order code. `--simulate` runs the old generated market for development only.

## Jarvis assistant
The **Jarvis** button opens a chat that answers from live app data, runs paper-only commands (market clock, budget, tabs), researches the web, posts automatic updates, and can listen and speak in Chrome or Edge. It needs a Claude API key: create `assistant.env` in this folder containing `ANTHROPIC_API_KEY=your-key`. Each message uses paid Claude API tokens. Jarvis has no tool for real orders or for connecting the broker.

## Tabs
1. **Markets** - all companies, filter by size (large/mid/small/micro/nano/penny), sector, Bull/Bear; sparklines; click a company for candles, EMA, support/resistance, candlestick & chart patterns, Fibonacci, pivots, P/E, EPS, P/B, ROE, ROCE, debt, market cap, 52-week range, peers, and "run the full AI committee".
2. **Order Block** - every candidate the AI analysed, with the Master Judge's gates, the Bull/Bear engine verdicts and the exact reason it traded or refused.
3. **AI Auto-Trading** - portfolio of open positions, trade history, equity curve; click a trade for the AI's loss investigation.
4. **Bull / Bear** - ranked lists across all tradable companies.
5. **Self-Learning** - loss diagnosis by cause, strategy versions, improvement log with every gate, self-heal incidents.
6. **Evaluation** - parameter-sensitivity heat-map and weakness detection.
7. **Audit** - independent re-computation checks (indicators, accounting, charges, circuit bands, no look-ahead, budget).
8. **Knowledge** - how the AI decides, every pattern with its *measured* edge, glossary.
9. **Reports** - daily results and performance by market regime.

**Budget bar (top):** the paper account starts at Rs 50,000 and the AI budget is the part of it the AI may use, split into equal slices of about Rs 1,000 across up to 5 companies. The amount is a hard cap, so profit is shown but not reinvested. Cash only, whole shares, no leverage; short-sale proceeds are not extra buying power; if positions are open a new budget starts when they close.

## How self-improvement works (and its limits)
* Every losing trade is diagnosed (stop too tight, counter-trend, weak volume, costs ate the edge, accounting mismatch, ...).
* At startup and after every close, before the next session can start, `fredasl/history.py` studies every company's full daily history. It proposes screener weights from the older 70% of days and adopts them only if accuracy on the newest 30%, which it never saw, really improves. Fundamentals are measured and reported. On the default fair market the correct outcome is no change at about 50% accuracy.
* After 8 losses the AI tests parameter changes and new safe-expression rules (`engine/exprlang.py`, no `eval`) on a research dataset: train, validation, then ONE look at an untouched test period, with a multiple-testing margin. Only a winner is promoted; live results far below the promise trigger automatic rollback.
* **Python source is never edited automatically.** Exceptions are contained, diagnosed, the failing stage is quarantined, and a patch proposal is written for a human. Broken invariants (negative cash, budget exceeded, accounting mismatch) halt trading until the audit is clean.
* Candlestick patterns are weighted by their *measured* forward return with a strict significance bar, so textbook patterns that do not work here carry little weight.

## Layout
`engine/` committee, broker, backtester, learning (from your ai-trader) - `fredasl/` universe, simulator, patterns, screener, budget, auto-trader, brain, research, evaluation, audit, service - `server.py`, `static/index.html`, `tests/`.
