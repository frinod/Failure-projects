"""Master decision layer + orchestrator.

MasterEngine runs the Bull Claude / Bear Claude / Boss Judge debate over the
results of the three analysis engines. The Boss Judge:
  * re-runs each engine's independent recomputation and checks every number
    the master agents cite,
  * requires every RELIABLE engine to approve (an engine on placeholder data
    abstains and can neither help nor block),
  * enforces hard risk-management gates (market open, data fresh, no
    conflicting position, broker risk rules, minimum R:R, daily loss limit).

Orchestrator ties the engines to the paper broker. It is the ONLY place that
can turn an approval into an order, which is how conflicting orders from
different agents are prevented.
"""
import hashlib
import math
import threading
import time
from dataclasses import asdict

import numpy as np

from . import analysis as A
from .debate import Argument, Claim, EngineBase, APPROVED, REJECTED, NEED_MORE, IMPROVE
from .analysis import _claim, QuantEngine

BUY, SELL, REJECT, WAIT, MORE = "APPROVE BUY", "APPROVE SELL", "REJECT TRADE", "WAIT FOR CONFIRMATION", "REQUEST MORE EVIDENCE"
SOFT_GATES = {"market_open", "data_fresh"}       # failing only these means WAIT, not REJECT

AGENT_NAMES = [("Technical", "Bull"), ("Technical", "Bear"), ("Technical", "Judge"),
               ("Fundamental", "Bull"), ("Fundamental", "Bear"), ("Fundamental", "Judge"),
               ("Quantitative", "Bull"), ("Quantitative", "Bear"), ("Quantitative", "Judge"),
               ("Master", "Bull Claude"), ("Master", "Bear Claude"), ("Master", "Boss Judge")]


def _index_trend(index_df):
    """+1 / -1 from EMA20 vs EMA60 of an index series (independent numpy path)."""
    if index_df is None or len(index_df) < 80:
        return None
    c = index_df["c"].values.astype(float)
    return 1 if A._np_ema(c, 20)[-1] > A._np_ema(c, 60)[-1] else -1


class MasterEngine(EngineBase):
    name = "master"
    approve_margin = 0.5
    min_bull_claims = 3
    TOL = QuantEngine.TOL
    verify = QuantEngine.verify

    def __init__(self):
        self.engines = {"technical": A.TechnicalEngine(), "fundamental": A.FundamentalEngine(), "quant": A.QuantEngine()}

    # ---------------------------------------------------------- facts / truth
    def facts(self, df, ctx):
        recs = ctx["engine_records"]
        reliable = {k: r for k, r in recs.items() if not r.get("abstain")}
        f = {"decisions": {k: r["verdict"]["decision"] for k, r in recs.items()},
             "abstained": [k for k, r in recs.items() if r.get("abstain")],
             "approved_engines": sum(1 for r in reliable.values() if r["verdict"]["decision"] == APPROVED),
             "rejected_engines": sum(1 for r in reliable.values() if r["verdict"]["decision"] == REJECTED),
             "reliable_engines": len(reliable)}
        f["tech"], f["quant"], f["fund"] = recs["technical"]["facts"], recs["quant"]["facts"], recs["fundamental"]["facts"]
        c = ctx["candidate"]
        f["rr"] = round(abs(c["target"] - c["entry"]) / abs(c["entry"] - c["stop"]), 4)
        f["index_trend"] = _index_trend(ctx.get("index_df"))
        ev = [e["days_away"] for e in f["fund"].get("events", []) if e.get("type") in A.EVENT_TYPES and 0 <= e["days_away"] <= 2]
        f["event_days_away"] = min(ev) if ev else None
        return f

    def recompute(self, df, ctx, cand, facts):
        """Boss Judge independence: re-run every engine from the raw bars and rebuild the metrics."""
        truth, approved, rejected, reliable = {}, 0, 0, 0
        for key, eng in self.engines.items():
            sub_ctx = {k: v for k, v in ctx.items() if k not in ("engine_records",)}
            rec = eng.run(ctx["symbol"], df, sub_ctx)
            sub_facts = rec["facts"]
            truth.update(eng.recompute(df, sub_ctx, cand, sub_facts))
            if not rec.get("abstain"):
                reliable += 1
                approved += rec["verdict"]["decision"] == APPROVED
                rejected += rec["verdict"]["decision"] == REJECTED
        truth.update({"approved_engines": approved, "rejected_engines": rejected, "reliable_engines": reliable,
                      "rr": round(abs(cand["target"] - cand["entry"]) / abs(cand["entry"] - cand["stop"]), 4),
                      "index_trend": _index_trend(ctx.get("index_df"))})
        return truth

    # ---------------------------------------------------------- agents
    def bull(self, facts, cand, extra, rnd, prev_bear=None):
        d = 1 if cand["side"] == "LONG" else -1
        t, q = facts["tech"], facts["quant"]
        cl = []
        a, r = facts["approved_engines"], facts["reliable_engines"]
        if a >= 1:
            cl.append(_claim("m_consensus", f"{a} of {r} reliable analysis engines approved this {cand['side']}"
                             + (f" ({', '.join(facts['abstained'])} abstained)." if facts["abstained"] else "."),
                             0.7 if a == r else 0.4, {"approved_engines": a, "reliable_engines": r}))
        if not t.get("insufficient"):
            if t["adx14"] >= 22:
                cl.append(_claim("m_trend", f"Trend strength ADX {t['adx14']:.0f}.", 0.3, {"adx14": t["adx14"]}))
            if t["rel_vol"] >= 1.3:
                cl.append(_claim("m_volume", f"Volume confirmation {t['rel_vol']:.1f}x average.", 0.4, {"rel_vol": t["rel_vol"]}))
            if t["htf_trend"] == d:
                cl.append(_claim("m_htf", "Higher-timeframe trend agrees.", 0.35, {"htf_trend": t["htf_trend"]}))
            opp = t["nearest_resistance"] if d > 0 else t["nearest_support"]
            if opp is None or abs(opp - cand["entry"]) >= 1.5 * cand["risk"]:
                cl.append(_claim("m_levels", "No opposing swing level before the target.", 0.3,
                                 {"nearest_resistance": t["nearest_resistance"], "nearest_support": t["nearest_support"]}))
        if not q.get("insufficient") and "mc_ev_R" in q and q["mc_ev_R"] > 0.15:
            cl.append(_claim("m_mc", f"Monte Carlo: {q['mc_p_target']:.0%} to reach target first, EV {q['mc_ev_R']:+.2f}R after costs.", 0.6,
                             {"mc_p_target": q["mc_p_target"], "mc_ev_R": q["mc_ev_R"]}))
        if facts["rr"] >= 2.0:
            cl.append(_claim("m_rr", f"Reward-to-risk {facts['rr']:.1f}.", 0.3, {"rr": facts["rr"]}))
        if facts["index_trend"] == d:
            cl.append(_claim("m_market", "The broad index trend is aligned with the trade.", 0.3, {"index_trend": d}))
        p = q.get("mc_p_target")
        return Argument("Master Bull Claude", "bull", cl, p, f"{len(cl)} points for executing the trade", rnd)

    def bear(self, facts, cand, bull, extra, rnd):
        d = 1 if cand["side"] == "LONG" else -1
        t, q = facts["tech"], facts["quant"]
        cl = []
        if facts["rejected_engines"] >= 1:
            who = [k for k, v in facts["decisions"].items() if v == REJECTED and k not in facts["abstained"]]
            cl.append(_claim("mb_dissent", f"Analysis engine(s) rejected the trade: {', '.join(who)}.", 0.9,
                             {"rejected_engines": facts["rejected_engines"]}))
        if facts["event_days_away"] is not None:
            cl.append(_claim("mb_event", f"A results/earnings event is {facts['event_days_away']} day(s) away.", 0.9, {"event_days_away": facts["event_days_away"]}))
        if not t.get("insufficient"):
            if t["rel_vol"] < 1.0:
                cl.append(_claim("mb_volume", f"Volume is below average ({t['rel_vol']:.1f}x).", 0.4, {"rel_vol": t["rel_vol"]}))
            if (d > 0 and t["rsi14"] > 75) or (d < 0 and t["rsi14"] < 25):
                cl.append(_claim("mb_stretched", f"RSI {t['rsi14']:.0f} is stretched in the trade direction.", 0.35, {"rsi14": t["rsi14"]}))
            opp = t["nearest_resistance"] if d > 0 else t["nearest_support"]
            if opp is not None and abs(opp - cand["entry"]) < 1.0 * cand["risk"]:
                cl.append(_claim("mb_level", f"Opposing swing level {opp} is closer than 1R.", 0.5,
                                 {"nearest_resistance": t["nearest_resistance"], "nearest_support": t["nearest_support"]}))
            if t["htf_trend"] != d:
                cl.append(_claim("mb_htf", "Trade is against the higher-timeframe trend.", 0.5, {"htf_trend": t["htf_trend"]}))
        if facts["index_trend"] is not None and facts["index_trend"] != d:
            cl.append(_claim("mb_market", "The broad index trend is against the trade.", 0.45, {"index_trend": facts["index_trend"]}))
        if not q.get("insufficient") and "cost_R" in q:
            if q["cost_R"] > 0.3:
                cl.append(_claim("mb_cost", f"Round-trip costs consume {q['cost_R']:.2f}R.", 0.45, {"cost_R": q["cost_R"]}))
            if q["vol_pct"] >= 0.9:
                cl.append(_claim("mb_vol", f"Volatility at the {q['vol_pct']:.0%} percentile raises gap and whipsaw risk.", 0.4, {"vol_pct": q["vol_pct"]}))
        return Argument("Master Bear Claude", "bear", cl, None, f"{len(cl)} reasons to reject or wait", rnd)

    # ---------------------------------------------------------- risk gates (the Boss Judge's hard rules)
    def gates(self, facts, cand, bull, bear, truth, ctx):
        g = []
        def need(key):
            return key in ctx and ctx[key] is not None
        for key, name, label in (("market_live", "market_open", "Exchange session is live"),
                                 ("data_fresh", "data_fresh", "Market data is fresh (not stale or simulated-while-closed)")):
            if not need(key):
                g.append({"name": name, "ok": False, "missing": True, "detail": f"{label}: status unknown"})
            else:
                g.append({"name": name, "ok": bool(ctx[key]), "detail": label})
        g.append({"name": "min_rr", "ok": truth["rr"] >= 1.5, "detail": f"R:R {truth['rr']:.2f} (minimum 1.5)"})
        g.append({"name": "no_conflicting_position", "ok": not ctx.get("has_position", False),
                  "detail": "No open position or in-flight decision for this symbol"})
        g.append({"name": "daily_loss_ok", "ok": not ctx.get("halted", False), "detail": "Daily loss limit not breached"})
        rc = ctx.get("risk_check")
        if rc is None:
            g.append({"name": "risk_limits", "ok": False, "missing": True, "detail": "Broker risk check unavailable"})
        else:
            g.append({"name": "risk_limits", "ok": bool(rc["ok"]), "detail": rc["reason"] or "Passes position, risk-per-trade and cash limits"})
        return g

    def evidence_for(self, key, df, ctx, cand, facts):
        return {}


# ============================================================ orchestrator
def _hash(*parts) -> str:
    return hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:10]


def compact(analysis: dict) -> dict:
    """Small, JSON-safe snapshot stored with every trade so losses can be analysed later."""
    def claims(rec, side):
        rnd = rec["rounds"][-1] if rec.get("rounds") else None
        return [{"id": c["id"], "text": c["text"], "w": c["weight"], "status": c["status"]} for c in (rnd[side]["claims"] if rnd else [])]
    eng = analysis["engines"]
    tf = eng["technical"]["facts"]
    return {"analysis_id": analysis["id"], "decision": analysis["decision"], "candidate": analysis["candidate"],
            "verdicts": {k: v["verdict"]["decision"] for k, v in eng.items()}, "abstained": [k for k, v in eng.items() if v.get("abstain")],
            "master_verdict": analysis["master"]["verdict"]["decision"],
            "probability": analysis["master"]["rounds"][-1]["bull"].get("probability"),
            "bull_claims": claims(analysis["master"], "bull"), "bear_claims": claims(analysis["master"], "bear"),
            "features": {k: tf.get(k) for k in ("close", "atr14", "adx14", "rel_vol", "rsi14", "htf_trend", "vwap", "ema21",
                                                "nearest_resistance", "nearest_support", "bar_of_day", "supertrend_dir")},
            "quant": {k: eng["quant"]["facts"].get(k) for k in ("mc_p_target", "mc_ev_R", "cost_R", "trend_t", "vol_pct")},
            "strategy_version": analysis.get("strategy_version"), "regime": analysis.get("regime")}


class Orchestrator:
    def __init__(self, narrator=None, journal=None):
        self.master = MasterEngine()
        self.narrator = narrator
        self.journal = journal
        self.board = {f"{e} {r}": {"agent": f"{e} {r}", "engine": e, "role": r, "state": "idle", "symbol": None, "summary": "", "claims": 0,
                                   "probability": None, "decision": None, "ts": None} for e, r in AGENT_NAMES}
        self._lock = threading.Lock()
        self._inflight: set = set()
        self.history: list = []

    # ---------------------------------------------------------- analysis
    def analyze(self, symbol, df, *, fundamentals=None, params=None, broker=None, market_live=None, data_fresh=None,
                index_df=None, strategy_stats=None, strategy_pnl=None, today=None, slippage_bps=5.0,
                strategy_version=None, regime=None, strategy=None) -> dict:
        t0 = time.time()
        cand = A.candidate_from_strategy(df, strategy[0], strategy[1]) if strategy else A.make_candidate(df, params)
        aid = _hash(symbol, len(df), df["t"].iloc[-1] if len(df) else 0, time.time())
        out = {"id": aid, "symbol": symbol, "ts": time.time(), "candidate": cand, "engines": {}, "master": None,
               "decision": REJECT, "plan": None, "strategy_version": strategy_version, "regime": regime}
        self._mark("analyzing", symbol)
        if cand is None:
            n = len(df)
            out["summary"] = ("Not enough history (%d bars, need 260+) to form a candidate." % n) if n < 260 else \
                "No clear directional bias: the trend/momentum vote was below the threshold, so no trade candidate was formed."
            out["decision"] = REJECT
            self._finish(out)
            return out
        has_pos = bool(broker and symbol in broker.positions) or symbol in self._inflight
        size = broker.size_for_risk(symbol, cand["entry"], cand["stop"]) if broker else None
        ctx = {"symbol": symbol, "candidate": cand, "fundamentals": fundamentals, "params": params or {}, "size": size,
               "strategy_stats": strategy_stats, "strategy_pnl": strategy_pnl, "slippage_bps": slippage_bps,
               "capital": broker.initial_capital if broker else 1_000_000.0, "today": today}
        recs = {}
        for key, eng in self.master.engines.items():
            recs[key] = eng.run(symbol, df, ctx)
        out["engines"] = recs
        side = "BUY" if cand["side"] == "LONG" else "SELL"
        rc = broker.preview_order(symbol, side, size or 1, "MARKET", None, "MIS", cand["stop"], cand["target"]) if broker else None
        mctx = {**ctx, "engine_records": recs, "index_df": index_df, "market_live": market_live, "data_fresh": data_fresh,
                "has_position": has_pos, "halted": bool(broker and broker.halted),
                "risk_check": None if broker is None else (rc if size else {"ok": False, "reason": "Position size is zero under the risk limits."})}
        m = self.master.run(symbol, df, mctx)
        out["master"] = m
        v = m["verdict"]
        failed = [g["name"] for g in v["gates"] if not g["ok"] and not g.get("missing")]
        if v["decision"] == APPROVED:
            out["decision"] = BUY if cand["side"] == "LONG" else SELL
            out["plan"] = {"symbol": symbol, "side": side, "qty": int(size), "entry": cand["entry"], "stop": cand["stop"],
                           "target": cand["target"], "product": "MIS", "rr": cand["rr"]}
        elif v["decision"] == IMPROVE:
            out["decision"] = MORE
        elif v["decision"] == NEED_MORE:
            out["decision"] = MORE if any(g.get("missing") for g in v["gates"]) else WAIT
        else:   # REJECTED
            only_soft = failed and all(n in SOFT_GATES for n in failed) and not any(
                c["status"] == "verified" and c["weight"] >= 0.8 for c in m["rounds"][-1]["bear"]["claims"])
            out["decision"] = WAIT if only_soft else REJECT
        out["summary"] = self._summary(out)
        out["elapsed_ms"] = int((time.time() - t0) * 1000)
        if self.narrator and out["decision"] in (BUY, SELL, WAIT):
            try:
                out["narrative"] = self.narrator.narrate(out)
            except Exception as e:      # narration must never affect a decision
                out["narrative_error"] = str(e)
        self._finish(out)
        return out

    @staticmethod
    def _summary(o) -> str:
        c, m = o["candidate"], o["master"]
        engs = ", ".join(f"{k}: {'abstain' if v.get('abstain') else v['verdict']['decision']}" for k, v in o["engines"].items())
        v = m["verdict"]
        why = v["rationale"][0] if v["rationale"] else ""
        return (f"{o['symbol']} candidate {c['side']} @ {c['entry']} (stop {c['stop']}, target {c['target']}, R:R {c['rr']:.1f}). "
                f"Engines -> {engs}. Boss Judge: {o['decision']}. {why}")

    def _mark(self, state, symbol):
        with self._lock:
            for a in self.board.values():
                a["state"], a["symbol"] = state, symbol

    def _finish(self, o):
        now = time.time()
        with self._lock:
            for a in self.board.values():
                a["state"], a["symbol"], a["ts"] = "done", o["symbol"], now
            m = o.get("master")
            engs = o.get("engines", {})
            names = {"technical": "Technical", "fundamental": "Fundamental", "quant": "Quantitative"}
            for key, label in names.items():
                rec = engs.get(key)
                if not rec or not rec.get("rounds"):
                    for r in ("Bull", "Bear", "Judge"):
                        self.board[f"{label} {r}"].update(summary="No candidate / insufficient data", claims=0, decision=None, probability=None)
                    continue
                last = rec["rounds"][-1]
                self.board[f"{label} Bull"].update(summary=last["bull"]["summary"], claims=len(last["bull"]["claims"]), probability=last["bull"].get("probability"), decision=None)
                self.board[f"{label} Bear"].update(summary=last["bear"]["summary"], claims=len(last["bear"]["claims"]), probability=None, decision=None)
                vd = "ABSTAIN" if rec.get("abstain") else rec["verdict"]["decision"]
                self.board[f"{label} Judge"].update(summary=(rec["verdict"]["rationale"] or [""])[0], claims=None, decision=vd, probability=None)
            if m and m.get("rounds"):
                last = m["rounds"][-1]
                self.board["Master Bull Claude"].update(summary=last["bull"]["summary"], claims=len(last["bull"]["claims"]), probability=last["bull"].get("probability"), decision=None)
                self.board["Master Bear Claude"].update(summary=last["bear"]["summary"], claims=len(last["bear"]["claims"]), probability=None, decision=None)
                self.board["Master Boss Judge"].update(summary=(m["verdict"]["rationale"] or [""])[0], claims=None, decision=o["decision"], probability=None)
            elif o.get("decision"):
                self.board["Master Boss Judge"].update(summary=o.get("summary", ""), decision=o["decision"])
            self.history.append({"id": o["id"], "symbol": o["symbol"], "ts": o["ts"], "decision": o["decision"], "summary": o.get("summary", ""), "has_candidate": o.get("candidate") is not None})
            self.history = self.history[-200:]
        if self.journal is not None:
            try:
                self.journal.log_decision(o)
            except Exception:
                pass

    # ---------------------------------------------------------- execution (single door to the broker)
    def execute(self, analysis: dict, broker, now_ts=None, meta_extra=None):
        """Place the approved paper trade. Returns (order | None, reason)."""
        plan = analysis.get("plan")
        if analysis["decision"] not in (BUY, SELL) or not plan:
            return None, "not approved"
        sym = plan["symbol"]
        with self._lock:
            if sym in self._inflight or sym in broker.positions:
                return None, "position or decision already in flight for this symbol"
            self._inflight.add(sym)
        try:
            o = broker.place_order(sym, plan["side"], plan["qty"], "MARKET", None, plan["product"], plan["stop"], plan["target"], None,
                                  client_id=f"auto-{analysis['id']}", meta={**compact(analysis), **(meta_extra or {})})
            return o, "executed"
        except Exception as e:      # RejectedOrder or anything unexpected: report, never crash the loop
            return None, f"rejected by broker: {e}"
        finally:
            with self._lock:
                self._inflight.discard(sym)
