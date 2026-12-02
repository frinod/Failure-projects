import pytest
from engine.master import Orchestrator, BUY, SELL


class Eager(Orchestrator):
    """Test double: approves every shortlisted name with a 1% stop / 2% target so the BUDGET plumbing is exercised."""
    def analyze(self, symbol, df, *, broker=None, **kw):
        px = float(df["c"].iloc[-1])
        long_ = df["c"].iloc[-1] >= df["c"].iloc[-12]
        side = "BUY" if long_ else "SELL"
        stop, target = (px * .99, px * 1.02) if long_ else (px * 1.01, px * .98)
        qty = broker.size_for_risk(symbol, px, stop)
        cand = {"entry": px, "stop": stop, "target": target, "rr": 2.0, "side": "LONG" if long_ else "SHORT"}
        dec = BUY if long_ else SELL
        return {"id": f"t{symbol}{len(df)}", "symbol": symbol, "decision": dec if qty else "REJECT TRADE", "candidate": cand, "master": None, "engines": {},
                "plan": {"symbol": symbol, "side": side, "qty": qty, "entry": px, "stop": stop, "target": target, "product": "MIS", "rr": 2.0}}

    def execute(self, analysis, broker, now_ts=None, meta_extra=None):
        p = analysis["plan"]
        try:
            return broker.place_order(p["symbol"], p["side"], p["qty"], "MARKET", None, "MIS", p["stop"], p["target"], None, meta=meta_extra or {}), "executed"
        except Exception as e:
            return None, str(e)
