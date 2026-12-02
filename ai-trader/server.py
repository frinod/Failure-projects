"""Flask API + static UI for the paper-trading platform.

Run:  python server.py   then open http://127.0.0.1:8000
Data is SIMULATED until a licensed provider is plugged into engine.market.DataFeed.
"""
import math
import os
import threading
import time

import pandas as pd
from flask import Flask, jsonify, request, send_from_directory

from engine import indicators as ind
from engine.hub import Hub
from engine.market import META, SimFeed, market_status
from engine import timemachine as TM
from engine.paper import PaperBroker, RejectedOrder

BASE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=os.path.join(BASE, "static"))

TICK_SECONDS = float(os.environ.get("TICK_SECONDS", "1.0"))   # one simulated 1-min bar per tick
feed = SimFeed(history=int(os.environ.get('HISTORY_BARS', '6000')))
broker = PaperBroker(capital=1_000_000, slippage_bps=5, db_path=os.path.join(BASE, "data", "paper.db"))
TIMEFRAMES = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60}
lock = threading.RLock()

# seed broker prices from the history so orders can be priced immediately
for sym, bars in feed.bars.items():
    b = bars[-1]
    broker.on_bar(sym, b["o"], b["h"], b["l"], b["c"], b["t"])
broker.snapshot()
hub = Hub(feed, broker, os.path.join(BASE, 'data'), sim_mode=os.environ.get('REAL_FEED') != '1', lock=lock)


def _clean(o):
    """Make a structure JSON-safe (no NaN / Infinity)."""
    if isinstance(o, float):
        return None if (math.isnan(o) or math.isinf(o)) else o
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def ok(data, code=200):
    return jsonify(_clean(data)), code


def ticker():
    while True:
        time.sleep(TICK_SECONDS)
        with lock:
            bars = feed.step()
            for sym, b in bars.items():
                broker.on_bar(sym, b["o"], b["h"], b["l"], b["c"], b["t"])
            broker.snapshot(time.time())
        try:
            hub.scan()                       # takes the same lock per symbol, so the API stays responsive
            hub.maybe_autostart_time_machine()
        except Exception as e:
            hub.log("error", repr(e))


# ------------------------------------------------------------------ committee / learning / time machine
@app.get("/api/flow")
def flow():
    return ok(hub.flow_payload())


@app.get("/flow")
def flow_page():
    return send_from_directory(app.static_folder, "flow.html")


@app.get("/api/agents")
def agents():
    return ok(hub.agents_payload())


@app.get("/api/analysis")
def analysis():
    sym = request.args.get("symbol", "RELIANCE")
    if sym not in META or not META[sym]["tradable"]:
        return ok({"error": "unknown symbol"}, 400)
    if request.args.get("fresh") == "1" or sym not in hub.last:
        hub.analyze(sym)
    return ok(hub.last[sym])


@app.post("/api/auto")
def auto():
    hub.set_auto(bool((request.get_json(force=True) or {}).get("on")))
    return ok({"auto": hub.auto})


@app.get("/api/learning")
def learning():
    return ok(hub.learning_payload())


@app.post("/api/learning/improve")
def learning_improve():
    name = (request.get_json(force=True) or {}).get("strategy") or hub.learner.registry.active_name()
    return ok({"started": hub.start_job("improve", lambda: hub.improve(name))})


@app.post("/api/learning/rollback")
def learning_rollback():
    d = request.get_json(force=True) or {}
    r = hub.learner.registry.rollback(d.get("strategy") or hub.learner.registry.active_name(), "manual rollback by user")
    return ok({"restored": r["label"] if r else None})


@app.post("/api/learning/strategy")
def learning_strategy():
    try:
        hub.learner.registry.set_active_name((request.get_json(force=True) or {}).get("strategy"))
        return ok({"active": hub.learner.registry.active_name()})
    except ValueError as e:
        return ok({"error": str(e)}, 400)


@app.post("/api/proposals/<int:pid>")
def proposal(pid):
    approve = (request.get_json(force=True) or {}).get("approve")
    return ok({"updated": hub.journal.decide_proposal(pid, bool(approve)),
               "note": "Recorded only. Nothing is changed automatically; a developer must implement approved proposals."})


@app.get("/api/timemachine")
def timemachine():
    s = hub.tm.status()
    s["job"] = {k: v for k, v in (hub.jobs.get("timemachine") or {}).items() if k != "result"}
    return ok(s)


@app.post("/api/timemachine/run")
def timemachine_run():
    if market_status()["is_live"]:
        return ok({"error": "The real market is open. The Time Machine only runs when it is closed."}, 409)
    return ok({"started": hub.start_job("timemachine", hub.run_time_machine)})


@app.get("/api/reports")
def reports():
    trades = list(broker.trades)
    return ok({"daily": TM.daily_report(trades, request.args.get("day")), "monthly": TM.monthly_report(trades, request.args.get("month"))})


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/ai")
def ai_page():
    return send_from_directory(app.static_folder, "ai.html")


@app.get("/favicon.ico")
def favicon():
    return "", 204


@app.get("/api/status")
def status():
    s = market_status()
    s["data_source"] = feed.source
    s["data_is_live"] = False   # simulated feed is never live market data
    s["warning"] = ("Simulated prices - not real market data."
                    + ("" if s["is_live"] else " Real market is closed."))
    return ok(s)


@app.get("/api/quotes")
def quotes():
    with lock:
        return ok([feed.quote(s) for s in feed.bars])


@app.get("/api/candles")
def candles():
    sym = request.args.get("symbol", "RELIANCE")
    tf = request.args.get("tf", "1m")
    kind = request.args.get("type", "candles")
    limit = min(int(request.args.get("limit", 300)), 1500)
    if sym not in feed.bars or tf not in TIMEFRAMES:
        return ok({"error": "unknown symbol or timeframe"}, 400)
    with lock:
        df = pd.DataFrame(feed.bars[sym])
    df = ind.resample(df, TIMEFRAMES[tf])
    indicators = ind.compute_all(df)          # computed on real OHLC, even for Heikin-Ashi display
    view = ind.heikin_ashi(df) if kind == "heikin" else df
    sl = slice(-limit, None)
    out = {"symbol": sym, "tf": tf, "type": kind, "source": feed.source,
           "candles": view.iloc[sl].to_dict("records"),
           "indicators": {k: v[sl] for k, v in indicators.items()}}
    expr = request.args.get("expr", "").strip()
    if expr:
        from engine import exprlang
        try:
            out["custom"] = exprlang.indicator_values(expr[:300], df)[sl]
        except Exception as e:
            out["custom_error"] = str(e)[:200]
    if len(df) > 1:
        # classic pivots from the previous 375-minute 'day' of 1m bars
        raw = pd.DataFrame(feed.bars[sym][-750:-375] or feed.bars[sym][:375])
        out["pivots"] = ind.pivots(raw["h"].max(), raw["l"].min(), raw["c"].iloc[-1])
    return ok(out)


@app.get("/api/state")
def state():
    with lock:
        trades = list(reversed(broker.trades[-100:]))
        orders = [o.__dict__ for o in reversed(broker.orders[-50:])]
        curve = broker.equity_curve[-600:]
        return ok({
            "summary": broker.summary(), "positions": broker.positions_view(),
            "trades": trades, "orders": orders, "equity_curve": curve,
            "risk": broker.risk.__dict__,
        })


@app.post("/api/order")
def order():
    d = request.get_json(force=True)
    sym = d.get("symbol")
    if sym not in META or not META[sym]["tradable"]:
        return ok({"error": f"{sym} is not tradable"}, 400)
    try:
        with lock:
            o = broker.place_order(
                sym, d["side"], int(d["qty"]), d.get("order_type", "MARKET"),
                _num(d.get("limit_price")), d.get("product", "MIS"),
                _num(d.get("stop_loss")), _num(d.get("target")),
                (_num(d.get("trail_pct")) or 0) / 100 or None, d.get("client_id"),
                {"source": "manual"})
        return ok({"order": o.__dict__})
    except RejectedOrder as e:
        return ok({"error": str(e)}, 422)
    except (KeyError, ValueError, TypeError) as e:
        return ok({"error": f"bad request: {e}"}, 400)


def _num(v):
    return None if v in (None, "", 0) else float(v)


@app.post("/api/close")
def close():
    sym = (request.get_json(force=True) or {}).get("symbol")
    with lock:
        done = broker.close_position(sym) if sym else (broker.square_off_intraday() or True)
    return ok({"closed": bool(done)})


@app.post("/api/cancel")
def cancel():
    with lock:
        return ok({"cancelled": broker.cancel_order((request.get_json(force=True) or {}).get("id"))})


@app.post("/api/new_day")
def new_day():
    with lock:
        broker.new_trading_day()
    return ok({"ok": True})


if __name__ == "__main__":
    threading.Thread(target=ticker, daemon=True).start()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 8000)), threaded=True)
