"""FREDASL AI Trades - web server.   python server.py [--port 8000] [--seed 1] [--interval 1.5] [--budget 10000] [--edge 0]"""
from __future__ import annotations
import argparse
import math
import os

import numpy as np
from flask import Flask, jsonify, request, send_from_directory
from flask.json.provider import DefaultJSONProvider

from fredasl.budget import PAPER_ACCOUNT
from fredasl.service import Service

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")
AVAILABLE_BEFORE_CONNECT = {"state", "real", "real_connect", "platform", "jarvis", "jarvis_chat", "jarvis_reset"}


class Provider(DefaultJSONProvider):
    @staticmethod
    def _clean(o):
        if isinstance(o, dict):
            return {str(k): Provider._clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [Provider._clean(v) for v in o]
        if isinstance(o, (np.floating, float)):
            return None if not math.isfinite(float(o)) else float(o)
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.bool_):
            return bool(o)
        if isinstance(o, np.ndarray):
            return Provider._clean(o.tolist())
        if isinstance(o, np.str_):
            return str(o)
        return o

    def response(self, *args, **kwargs):
        return super().response(*[self._clean(a) for a in args], **kwargs)


def create_app(svc: Service) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.json = Provider(app)
    app.config["SVC"] = svc

    def api(fn):
        def wrap(*a, **k):
            if svc.w is None and fn.__name__ not in AVAILABLE_BEFORE_CONNECT:
                return jsonify({"error": "Press Connect Angel One on the Real Prices tab first."}), 409
            try:
                return jsonify(fn(*a, **k))
            except KeyError as e:
                return jsonify({"error": f"not found: {e.args[0]}"}), 404
            except ValueError as e:
                return jsonify({"error": str(e)}), 400
        wrap.__name__ = fn.__name__
        return wrap

    g = lambda k, d="": request.args.get(k, d)

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/api/state")
    @api
    def state():
        return svc.state()

    @app.post("/api/budget")
    @api
    def budget():
        body = request.get_json(silent=True) or {}
        try:
            amount = float(body.get("amount"))
        except (TypeError, ValueError):
            raise ValueError("amount must be a number")
        return svc.set_budget(amount)

    @app.post("/api/control")
    @api
    def control():
        b = request.get_json(silent=True) or {}
        return svc.control(b.get("action", ""), int(b.get("n", 1)), b.get("interval"))

    @app.get("/api/real")
    @api
    def real():
        return svc.real_view()

    @app.post("/api/real/connect")
    @api
    def real_connect():
        return svc.connect_real()

    @app.post("/api/platform")
    @api
    def platform():
        return svc.set_platform((request.get_json(silent=True) or {}).get("platform", ""))

    @app.get("/api/jarvis")
    @api
    def jarvis():
        return svc.jarvis.view(int(g("since", "0") or 0))

    @app.post("/api/jarvis/chat")
    @api
    def jarvis_chat():
        return svc.jarvis.chat((request.get_json(silent=True) or {}).get("message", ""))

    @app.post("/api/jarvis/reset")
    @api
    def jarvis_reset():
        return svc.jarvis.reset()

    @app.get("/api/market")
    @api
    def market():
        return svc.market()

    @app.get("/api/companies")
    @api
    def companies():
        return svc.companies(g("q"), g("tier"), g("sector"), g("sort", "mcap_cr"), g("order", "desc"), int(g("page", "1") or 1), int(g("size", "40") or 40),
                             g("side"), g("eligible") in ("1", "true"))

    @app.get("/api/company/<symbol>")
    @api
    def company(symbol):
        return svc.company(symbol)

    @app.post("/api/company/<symbol>/analyze")
    @api
    def analyze(symbol):
        return svc.analyze(symbol)

    @app.get("/api/screener")
    @api
    def screener():
        return svc.screener(g("side", "bull"), int(g("k", "25") or 25))

    @app.get("/api/orderblock")
    @api
    def orderblock():
        return svc.order_block(g("status"), g("history") in ("1", "true"))

    @app.get("/api/portfolio")
    @api
    def portfolio():
        return svc.portfolio()

    @app.get("/api/trade/<tid>")
    @api
    def trade(tid):
        return svc.trade(tid)

    @app.get("/api/learning")
    @api
    def learning():
        return svc.learning()

    @app.post("/api/stage/<stage>/release")
    @api
    def release(stage):
        return svc.release_stage(stage)

    @app.post("/api/resume")
    @api
    def resume():
        return svc.resume_trading()

    @app.get("/api/evaluation")
    @api
    def evaluation():
        return svc.evaluation(g("refresh") in ("1", "true"))

    @app.get("/api/audit")
    @api
    def audit():
        return svc.audit()

    @app.get("/api/knowledge")
    @api
    def knowledge():
        return svc.knowledge()

    @app.get("/api/reports")
    @api
    def reports():
        return svc.reports()

    return app


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--edge", type=float, default=0.0, help="0 = fair random market (default). >0 plants a learnable edge, for pipeline demos only")
    ap.add_argument("--interval", type=float, default=1.5, help="seconds per 5-minute market bar")
    ap.add_argument("--budget", type=float, default=10000.0)
    ap.add_argument("--paused", action="store_true")
    ap.add_argument("--simulate", action="store_true", help="developer mode: generated prices instead of real Angel One prices")
    a = ap.parse_args()
    if a.budget > PAPER_ACCOUNT:
        ap.error(f"--budget cannot be more than the paper account of {PAPER_ACCOUNT:,.0f}")
    files = {} if a.simulate else {"journal_path": os.path.join(HERE, "data", "journal.db"), "ledger_path": os.path.join(HERE, "data", "paper_ledger.jsonl")}
    svc = Service(seed=a.seed, edge=a.edge, interval=a.interval, amount=a.budget, autoplay=not a.paused, real=not a.simulate, **files)
    svc.start()
    print(f"FREDASL AI Trades on http://{a.host}:{a.port}  ({'simulated' if a.simulate else 'real Angel One'} prices, paper trading only)")
    create_app(svc).run(host=a.host, port=a.port, threaded=True, debug=False)
