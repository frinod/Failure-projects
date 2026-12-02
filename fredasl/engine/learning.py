"""Self-learning loop.

  Journal           every decision, prediction, failure analysis, version and proposal (SQLite)
  analyze_failure   WHY did a trade lose?  (rule-based diagnosis with evidence and a proposed fix)
  StrategyRegistry  versioned strategy parameters, promotion, rollback
  improve           propose -> backtest -> validate on unseen data -> promote only if reliably better
  monitor_live      roll a version back automatically if live paper trades contradict its validation
  Learner           glue: listens for closed trades and keeps the books

What it will and will not do
  * It changes PARAMETERS of existing strategies (stops, targets, filters). It never edits source code.
  * Anything beyond parameters (new rules, gate changes, suspected bugs) becomes a PROPOSAL that waits for a human.
  * Overfitting guards: time-ordered train / validation / test, a multiple-testing penalty that grows with the
    number of candidates tried, robustness to neighbouring parameters, per-regime and gap-day checks, and a final
    test on data the search never touched.
  * On data with no real edge the loop should (and in the tests, does) decline to promote anything.
"""
from __future__ import annotations
import json
import math
import sqlite3
import threading
import time

import numpy as np

from . import backtest as bt
from . import strategies as strat
from .backtest import r_multiple

# ---------------------------------------------------------------- failure analysis
QUESTIONS = {
    "TECH_WRONG": "Was the technical analysis incorrect?",
    "VOLUME_WEAK": "Was the volume confirmation insufficient?",
    "SR_MISJUDGED": "Was the support or resistance level incorrectly identified?",
    "EVENT_GAP": "Did an unexpected market event affect the trade?",
    "ENTRY_EXTENDED": "Was the entry timing incorrect (chasing an extended move)?",
    "ENTRY_REVERSAL": "Was the entry timing incorrect (right direction, gave it all back)?",
    "STOP_TOO_TIGHT": "Was the stop-loss placed incorrectly?",
    "COST_DRAG": "Did trading costs turn a small winner into a loser?",
    "COUNTER_TREND": "Did the trade fight the higher-timeframe trend?",
    "WEAK_TREND": "Was there too little trend strength to trade?",
    "REGIME_MISMATCH": "Did the market behave differently from the conditions the strategy was built for?",
    "PROB_OVERCONFIDENT": "Did the mathematical model calculate the probability incorrectly?",
    "AGENT_OVERRULED": "Did an AI agent miss (or get overruled on) important information?",
    "LOGIC_ERROR": "Did the trading script contain a logical error?",
}


def _features(trade):
    m = trade.get("meta") or {}
    f = m.get("features") or {}
    side = 1 if trade["side"] == "LONG" else -1
    htf = m.get("htf_aligned")
    if htf is None and f.get("htf_trend") is not None:
        htf = f["htf_trend"] == side
    return {"rel_vol": m.get("rel_vol", f.get("rel_vol")), "adx": m.get("adx", f.get("adx14")),
            "rsi": m.get("rsi", f.get("rsi14")), "atr": m.get("atr", f.get("atr14")), "htf_aligned": htf,
            "regime": m.get("regime"), "ema21": f.get("ema21"), "res": f.get("nearest_resistance"), "sup": f.get("nearest_support"),
            "stop_atr": m.get("stop_atr"), "prob": m.get("probability"), "quant": m.get("quant") or {},
            "bear": m.get("bear_claims") or [], "bar_of_day": f.get("bar_of_day")}


def trade_geometry(t):
    d = 1 if t["side"] == "LONG" else -1
    risk = abs(t["entry_price"] - (t.get("initial_stop") or t["entry_price"]))
    if risk <= 0:
        return {"risk": 0, "r": 0.0, "mae": 0.0, "mfe": 0.0, "slip_r": 0.0}
    hi, lo = t.get("entry_extreme_hi", t["entry_price"]), t.get("entry_extreme_lo", t["entry_price"])
    mfe = ((hi - t["entry_price"]) if d > 0 else (t["entry_price"] - lo)) / risk
    mae = ((t["entry_price"] - lo) if d > 0 else (hi - t["entry_price"])) / risk
    stop = t.get("initial_stop")
    slip_r = ((stop - t["exit_price"]) if d > 0 else (t["exit_price"] - stop)) / risk if t["exit_reason"] == "STOP_LOSS" and stop else 0.0
    return {"risk": risk, "r": t["net_pnl"] / (risk * t["qty"]), "mae": max(0.0, mae), "mfe": max(0.0, mfe), "slip_r": slip_r}


def analyze_failure(trade: dict, future_closes: list | None = None, params: dict | None = None) -> dict:
    """Diagnose a losing trade. `future_closes` = prices AFTER the exit (if known) lets us test
    'was the stop simply too tight?'. Returns causes sorted by weight, each with evidence and a fix."""
    g = trade_geometry(trade)
    f = _features(trade)
    d = 1 if trade["side"] == "LONG" else -1
    causes = []

    def add(code, weight, evidence, fix=None):
        causes.append({"code": code, "question": QUESTIONS[code], "weight": round(weight, 3), "evidence": evidence, "fix": fix})

    # script / accounting integrity first
    if abs(trade["net_pnl"] - (trade["gross_pnl"] - trade["costs"])) > 1.0 or any(
            isinstance(trade.get(k), float) and not math.isfinite(trade[k]) for k in ("net_pnl", "gross_pnl", "exit_price")):
        add("LOGIC_ERROR", 1.0, f"net {trade['net_pnl']} != gross {trade['gross_pnl']} - costs {trade['costs']}: accounting mismatch, needs human review.")
    if trade["exit_reason"] == "STOP_LOSS" and g["slip_r"] >= 0.6:
        add("EVENT_GAP", 0.9, f"Stop filled {g['slip_r']:.1f}R beyond the stop price: gap or fast move, not a normal stop-out.")
    if trade["gross_pnl"] > 0 >= trade["net_pnl"]:
        add("COST_DRAG", 0.8, f"Gross +{trade['gross_pnl']:.0f} but costs {trade['costs']:.0f} made it a loss: target too close for the cost level.",
            {"param": "rr", "op": "add", "value": 0.5})
    if f["rel_vol"] is not None and f["rel_vol"] < 1.0:
        add("VOLUME_WEAK", 0.6 + (0.2 if f["rel_vol"] < 0.7 else 0), f"Entered on relative volume {f['rel_vol']:.2f}x.", {"param": "min_rel_vol", "op": "set", "value": 1.0})
    if f["htf_aligned"] is False:
        add("COUNTER_TREND", 0.55, "Entry was against the higher-timeframe trend.", {"param": "htf_filter", "op": "set", "value": True})
    if f["adx"] is not None and f["adx"] < 18:
        add("WEAK_TREND", 0.45, f"ADX was only {f['adx']:.0f}.", {"param": "min_adx", "op": "set", "value": 20})
    if (d > 0 and f["rsi"] is not None and f["rsi"] > 70) or (d < 0 and f["rsi"] is not None and f["rsi"] < 30):
        add("ENTRY_EXTENDED", 0.5, f"Entered with RSI {f['rsi']:.0f}, after the move was already stretched.")
    if f["atr"] and f["ema21"] and abs(trade["entry_price"] - f["ema21"]) > 1.5 * f["atr"]:
        add("ENTRY_EXTENDED", 0.5, f"Entry was {abs(trade['entry_price'] - f['ema21']) / f['atr']:.1f} ATR from the EMA21: chasing.")
    if g["mfe"] >= 0.6 and trade["net_pnl"] <= 0:
        sa = trade.get("meta", {}).get("stop_atr")
        add("ENTRY_REVERSAL", 0.6, f"Price ran {g['mfe']:.1f}R in favour, then reversed to the stop: target too far or no trailing.",
            {"param": "rr", "op": "add", "value": -0.5})
    if trade["exit_reason"] == "STOP_LOSS":
        reached = bool(future_closes) and any((c >= trade["target"] if d > 0 else c <= trade["target"]) for c in future_closes[:24]) if trade.get("target") else False
        if reached:
            add("STOP_TOO_TIGHT", 0.9, "After the stop-out price went on to reach the original target within 24 bars.", {"param": "stop_atr", "op": "add", "value": 0.5})
        elif g["mae"] <= 1.2 and trade["bars_held"] <= 6:
            add("STOP_TOO_TIGHT", 0.4, f"Stopped within {trade['bars_held']} bars after only {g['mae']:.1f}R adverse excursion: possible noise stop.",
                {"param": "stop_atr", "op": "add", "value": 0.5})
    if g["mfe"] < 0.25 and trade["bars_held"] <= 8 and trade["net_pnl"] <= 0 and trade["exit_reason"] == "STOP_LOSS":
        add("TECH_WRONG", 0.5, f"Never moved in favour (best {g['mfe']:.2f}R) and was stopped in {trade['bars_held']} bars: the signal was wrong.")
    if f["regime"] in ("crash", "volatile"):
        add("REGIME_MISMATCH", 0.5, f"Traded during a '{f['regime']}' regime.")
    near = f["res"] if d > 0 else f["sup"]
    if near and f["atr"] and abs(near - trade["entry_price"]) < 1.0 * (g["risk"] or f["atr"]):
        add("SR_MISJUDGED", 0.55, f"Opposing swing level {near} was within 1R of entry.")
    p = f["prob"] if f["prob"] is not None else f["quant"].get("mc_p_target")
    if p is not None and p >= 0.5 and trade["net_pnl"] <= 0:
        add("PROB_OVERCONFIDENT", 0.35, f"The committee claimed {p:.0%} to reach the target; it lost.")
    warned = [c for c in f["bear"] if c.get("status") == "verified" and c.get("w", 0) >= 0.4]
    if warned:
        add("AGENT_OVERRULED", 0.5, "Bear agent raised verified objections that were overruled: " + "; ".join(c["text"] for c in warned[:2]))
    causes.sort(key=lambda c: -c["weight"])
    return {"trade_id": trade["id"], "symbol": trade["symbol"], "net_pnl": trade["net_pnl"], "r": round(g["r"], 2),
            "mae_R": round(g["mae"], 2), "mfe_R": round(g["mfe"], 2), "primary": causes[0]["code"] if causes else "UNEXPLAINED",
            "causes": causes, "summary": (causes[0]["evidence"] if causes else "Ordinary loss within the expected distribution; no specific cause found.")}


def apply_fix(strategy: str, params: dict, fix: dict):
    k = fix["param"]
    space = strat.SPACE.get(strategy, {}).get(k)
    if space is None:
        return None
    cur = params.get(k, strat.DEFAULTS[strategy].get(k))
    new = fix["value"] if fix["op"] == "set" else cur + fix["value"]
    if not isinstance(new, bool):
        new = min(space, key=lambda x: abs(x - new))
    if new == cur:
        return None
    return {**params, k: new}


def aggregate_failures(analyses: list[dict]) -> dict:
    by_code, fixes = {}, {}
    for a in analyses:
        by_code.setdefault(a["primary"], []).append(a)
        for c in a["causes"]:
            if c["fix"]:
                key = json.dumps(c["fix"], sort_keys=True)
                fixes[key] = fixes.get(key, 0.0) + c["weight"]
    return {"count": len(analyses),
            "by_primary": {k: {"n": len(v), "avg_r": round(float(np.mean([x["r"] for x in v])), 2)} for k, v in sorted(by_code.items(), key=lambda kv: -len(kv[1]))},
            "fixes": [{"fix": json.loads(k), "support": round(v, 2)} for k, v in sorted(fixes.items(), key=lambda kv: -kv[1])]}


# ---------------------------------------------------------------- journal
class Journal:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.RLock()
        with self.lock:
            for ddl in (
                "CREATE TABLE IF NOT EXISTS decisions (id TEXT PRIMARY KEY, ts REAL, symbol TEXT, decision TEXT, summary TEXT, record TEXT, trade_id TEXT)",
                "CREATE TABLE IF NOT EXISTS predictions (id INTEGER PRIMARY KEY AUTOINCREMENT, analysis_id TEXT, agent TEXT, p REAL, outcome REAL, ts REAL, source TEXT)",
                "CREATE TABLE IF NOT EXISTS failures (trade_id TEXT PRIMARY KEY, ts REAL, symbol TEXT, net_pnl REAL, primary_cause TEXT, detail TEXT, source TEXT)",
                "CREATE TABLE IF NOT EXISTS versions (id INTEGER PRIMARY KEY AUTOINCREMENT, strategy TEXT, version INTEGER, params TEXT, status TEXT, parent INTEGER, metrics TEXT, note TEXT, created REAL, UNIQUE(strategy, version))",
                "CREATE TABLE IF NOT EXISTS improvements (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, strategy TEXT, from_version INTEGER, to_version INTEGER, outcome TEXT, report TEXT)",
                "CREATE TABLE IF NOT EXISTS proposals (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, title TEXT, body TEXT, evidence TEXT, status TEXT, decided REAL)",
                "CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)"):
                self.db.execute(ddl)
            self.db.commit()

    def q(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def x(self, sql, args=()):
        with self.lock:
            cur = self.db.execute(sql, args)
            self.db.commit()
            return cur

    # ---- key/value
    def get(self, k, default=None):
        r = self.q("SELECT v FROM kv WHERE k=?", (k,))
        return json.loads(r[0][0]) if r else default

    def set(self, k, v):
        self.x("INSERT OR REPLACE INTO kv VALUES (?,?)", (k, json.dumps(v)))

    # ---- decisions and predictions
    def log_decision(self, a: dict):
        from .master import compact
        if a.get("candidate") is None:
            return
        rec = compact(a)
        rec["probs"] = {}
        for key, label in (("technical", "Technical Bull"), ("fundamental", "Fundamental Bull"), ("quant", "Quant Bull")):
            e = a["engines"].get(key)
            if e and e.get("rounds") and not e.get("abstain"):
                rec["probs"][label] = e["rounds"][-1]["bull"].get("probability")
        rec["probs"]["Master Bull Claude"] = rec.get("probability")
        self.x("INSERT OR REPLACE INTO decisions VALUES (?,?,?,?,?,?,NULL)",
               (a["id"], a["ts"], a["symbol"], a["decision"], a.get("summary", ""), json.dumps(rec, default=str)))

    def record_outcome(self, analysis_id: str, hit_target: bool, source: str = "live", ts: float | None = None):
        """Attach the realised outcome to every agent's probability for this analysis."""
        row = self.q("SELECT record FROM decisions WHERE id=?", (analysis_id,))
        if not row:
            return 0
        probs = json.loads(row[0][0]).get("probs", {})
        n = 0
        for agent, p in probs.items():
            if p is not None:
                self.x("INSERT INTO predictions (analysis_id, agent, p, outcome, ts, source) VALUES (?,?,?,?,?,?)",
                       (analysis_id, agent, float(p), 1.0 if hit_target else 0.0, ts or time.time(), source))
                n += 1
        return n

    def add_prediction(self, agent: str, p: float, outcome: bool, source: str, analysis_id: str = "", ts: float | None = None):
        self.x("INSERT INTO predictions (analysis_id, agent, p, outcome, ts, source) VALUES (?,?,?,?,?,?)",
               (analysis_id, agent, float(p), 1.0 if outcome else 0.0, ts or time.time(), source))

    def agent_accuracy(self) -> list[dict]:
        """Brier score vs always-predict-the-base-rate. skill > 0 means the agent's probabilities carry real information."""
        out = []
        for (agent,) in self.q("SELECT DISTINCT agent FROM predictions ORDER BY agent"):
            rows = self.q("SELECT p, outcome FROM predictions WHERE agent=?", (agent,))
            p, o = np.array([r[0] for r in rows]), np.array([r[1] for r in rows])
            base = float(o.mean())
            brier, ref = float(((p - o) ** 2).mean()), base * (1 - base)
            bins = []
            for lo, hi in ((0, .2), (.2, .4), (.4, .6), (.6, .8), (.8, 1.01)):
                m = (p >= lo) & (p < hi)
                if m.sum():
                    bins.append({"range": f"{lo:.1f}-{min(hi, 1):.1f}", "n": int(m.sum()), "predicted": round(float(p[m].mean()), 3), "actual": round(float(o[m].mean()), 3)})
            out.append({"agent": agent, "n": len(p), "brier": round(brier, 4), "base_rate": round(base, 3),
                        "skill": round(1 - brier / ref, 3) if ref > 0 else None, "calibration": bins})
        return out

    # ---- failures
    def save_failure(self, fa: dict, source: str = "live"):
        self.x("INSERT OR REPLACE INTO failures VALUES (?,?,?,?,?,?,?)",
               (fa["trade_id"], time.time(), fa["symbol"], fa["net_pnl"], fa["primary"], json.dumps(fa, default=str), source))

    def failures(self, source: str | None = None, limit: int = 500) -> list[dict]:
        rows = self.q("SELECT detail FROM failures" + (" WHERE source=?" if source else "") + " ORDER BY ts DESC LIMIT ?",
                      ((source, limit) if source else (limit,)))
        return [json.loads(r[0]) for r in rows]

    # ---- proposals (human-gated)
    def propose(self, title: str, body: str, evidence: dict | None = None) -> int | None:
        if self.q("SELECT 1 FROM proposals WHERE title=? AND status='pending'", (title,)):
            return None
        return self.x("INSERT INTO proposals (ts,title,body,evidence,status,decided) VALUES (?,?,?,?, 'pending', NULL)",
                      (time.time(), title, body, json.dumps(evidence or {}))).lastrowid

    def proposals(self, status: str | None = None) -> list[dict]:
        rows = self.q("SELECT id,ts,title,body,evidence,status,decided FROM proposals" + (" WHERE status=?" if status else "") + " ORDER BY id DESC",
                      (status,) if status else ())
        return [{"id": r[0], "ts": r[1], "title": r[2], "body": r[3], "evidence": json.loads(r[4]), "status": r[5], "decided": r[6]} for r in rows]

    def decide_proposal(self, pid: int, approve: bool) -> bool:
        """Records the human decision. Approval does NOT change any code: it marks the proposal as accepted for a developer to implement."""
        return self.x("UPDATE proposals SET status=?, decided=? WHERE id=? AND status='pending'",
                      ("approved" if approve else "rejected", time.time(), pid)).rowcount > 0


# ---------------------------------------------------------------- registry
class StrategyRegistry:
    def __init__(self, journal: Journal):
        self.j = journal
        for name, params in strat.DEFAULTS.items():
            if name != "custom" and not self.j.q("SELECT 1 FROM versions WHERE strategy=?", (name,)):
                self.j.x("INSERT INTO versions (strategy,version,params,status,parent,metrics,note,created) VALUES (?,?,?,?,?,?,?,?)",
                         (name, 1, json.dumps(params), "stable", None, "{}", "initial defaults", time.time()))
        if self.j.get("active_strategy") is None:
            self.j.set("active_strategy", "ema_cross")

    def _row(self, r):
        return {"strategy": r[0], "version": r[1], "params": json.loads(r[2]), "status": r[3], "parent": r[4],
                "metrics": json.loads(r[5]), "note": r[6], "created": r[7], "label": f"{r[0]}@v{r[1]}"}

    COLS = "strategy,version,params,status,parent,metrics,note,created"

    def active_name(self) -> str:
        return self.j.get("active_strategy", "ema_cross")

    def set_active_name(self, name: str):
        if name not in strat.DEFAULTS or name == "custom":
            raise ValueError(f"unknown strategy {name}")
        self.j.set("active_strategy", name)

    def current(self, name: str | None = None) -> dict:
        name = name or self.active_name()
        r = self.j.q(f"SELECT {self.COLS} FROM versions WHERE strategy=? AND status='stable' ORDER BY version DESC LIMIT 1", (name,))
        return self._row(r[0])

    def history(self, name: str | None = None) -> list[dict]:
        sql = f"SELECT {self.COLS} FROM versions" + (" WHERE strategy=?" if name else "") + " ORDER BY strategy, version"
        return [self._row(r) for r in self.j.q(sql, (name,) if name else ())]

    def promote(self, name: str, params: dict, metrics: dict, note: str) -> dict:
        cur = self.current(name)
        v = max(r["version"] for r in self.history(name)) + 1
        self.j.x("UPDATE versions SET status='superseded' WHERE strategy=? AND version=?", (name, cur["version"]))
        self.j.x("INSERT INTO versions (strategy,version,params,status,parent,metrics,note,created) VALUES (?,?,?,?,?,?,?,?)",
                 (name, v, json.dumps(params), "stable", cur["version"], json.dumps(metrics, default=str), note, time.time()))
        return self.current(name)

    def rollback(self, name: str, reason: str) -> dict | None:
        """Mark the current version rolled back and restore its parent as the stable version."""
        cur = self.current(name)
        if cur["parent"] is None:
            return None
        self.j.x("UPDATE versions SET status='rolled_back', note=note || ? WHERE strategy=? AND version=?",
                 (f" | ROLLED BACK: {reason}", name, cur["version"]))
        self.j.x("UPDATE versions SET status='stable' WHERE strategy=? AND version=?", (name, cur["parent"]))
        self.j.x("INSERT INTO improvements (ts,strategy,from_version,to_version,outcome,report) VALUES (?,?,?,?,?,?)",
                 (time.time(), name, cur["version"], cur["parent"], "ROLLED_BACK", json.dumps({"reason": reason})))
        return self.current(name)


# ---------------------------------------------------------------- improvement pipeline
def _m(r):
    keys = ("trades", "win_rate", "expectancy_R", "profit_factor", "max_dd_pct", "sharpe", "net_pnl", "total_costs", "return_pct")
    return {k: (None if (isinstance(r["metrics"][k], float) and not math.isfinite(r["metrics"][k])) else r["metrics"][k]) for k in keys}


def _regime_ok(*results, floor=-0.35, min_trades=10):
    pooled = {}
    for r in results:
        for k, v in r["by_regime"].items():
            a = pooled.setdefault(k, [0, 0.0])
            a[0] += v["trades"]
            a[1] += v["expectancy_R"] * v["trades"]
    bad = {k: round(s / n, 2) for k, (n, s) in pooled.items() if n >= min_trades and s / n < floor}
    return not bad, bad


def improve(ds: bt.Dataset, journal: Journal, registry: StrategyRegistry, strategy: str, seeds: list[dict] | None = None,
            holdout: bt.Dataset | None = None, n_random: int = 24, rng_seed: int = 0, min_trades: int = 30,
            symbols: list[str] | None = None, top_k: int = 3, apply: bool = True) -> dict:
    """Search for a better parameter set and promote it only if it holds up on unseen data.

    ds       development data (split by time into train / validation)
    holdout  data NEVER used in any search; if omitted the last 20% of `ds` is used and flagged as reused
    seeds    parameter variants suggested by failure analysis, tested alongside random search
    """
    t0 = time.time()
    cur = registry.current(strategy)
    base = cur["params"]
    sp = ds.split()
    train, val = sp["train"], sp["validation"]
    report = {"strategy": strategy, "from_version": cur["version"], "gates": [], "outcome": None, "seeds_used": len(seeds or [])}

    def gate(name, ok, detail):
        report["gates"].append({"name": name, "ok": bool(ok), "detail": detail})
        return ok

    def ev(params, period, dset=None):
        return bt.evaluate(dset or ds, strategy, params, period, symbols)

    base_train, base_val = ev(base, train), ev(base, val)
    report["baseline"] = {"train": _m(base_train), "validation": _m(base_val)}

    pool = []
    for fix in seeds or []:
        p = apply_fix(strategy, base, fix)
        if p:
            pool.append(p)
    cands = bt.optimize(ds, strategy, train, base, n_candidates=n_random, seed=rng_seed, symbols=symbols, min_trades=min_trades)
    for p in pool:
        r = ev(p, train)
        cands.append({"params": p, "metrics": r["metrics"], "score": bt.score(r["metrics"], min_trades)})
    seen, uniq = set(), []
    for c in sorted(cands, key=lambda c: -c["score"]):
        k = json.dumps(c["params"], sort_keys=True, default=str)
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    n_tried = len(uniq)
    report["candidates_tested"] = n_tried
    margin = 0.02 + 0.015 * math.log(max(n_tried, 2))                       # multiple-testing penalty
    report["required_margin_R"] = round(margin, 3)
    contenders = [c for c in uniq if c["params"] != base and c["score"] > float("-inf")][:top_k]
    report["top_train"] = [{"params": c["params"], "train": {k: c["metrics"][k] for k in ("trades", "expectancy_R", "profit_factor")}} for c in contenders]

    def finish(outcome, extra=None):
        report["outcome"] = outcome
        report.update(extra or {})
        report["elapsed_s"] = round(time.time() - t0, 1)
        journal.x("INSERT INTO improvements (ts,strategy,from_version,to_version,outcome,report) VALUES (?,?,?,?,?,?)",
                  (time.time(), strategy, cur["version"], report.get("to_version"), outcome, json.dumps(report, default=str)))
        return report

    if not contenders:
        return finish("NO_CHANGE", {"reason": "No candidate scored above the current version on the training period (or all had too few trades)."})

    min_val = max(15, min_trades // 2)
    scored = []
    for c in contenders:
        rv = ev(c["params"], val)
        scored.append((bt.score(rv["metrics"], min_val), c, rv))
    scored.sort(key=lambda x: -x[0])
    _, best, rv = scored[0]
    cm, bm = rv["metrics"], base_val["metrics"]
    report["candidate"] = {"params": best["params"], "train": _m({"metrics": best["metrics"]}), "validation": _m(rv)}

    ok = gate("validation_sample", cm["trades"] >= min_val, f"{cm['trades']} validation trades (need {min_val})")
    ok = gate("beats_baseline_by_margin", cm["expectancy_R"] >= bm["expectancy_R"] + margin,
              f"validation {cm['expectancy_R']:+.3f}R vs baseline {bm['expectancy_R']:+.3f}R + required margin {margin:.3f}R") and ok
    ok = gate("profit_factor", cm["profit_factor"] >= 1.05, f"validation profit factor {cm['profit_factor']:.2f} (need >= 1.05)") and ok
    ok = gate("drawdown", cm["max_dd_pct"] <= 10.0, f"validation max drawdown {cm['max_dd_pct']:.1f}% (limit 10%)") and ok
    rok, bad = _regime_ok(ev(best["params"], train), rv)
    ok = gate("regime_robustness", rok, "no regime loses badly" if rok else f"loses in regimes: {bad}") and ok
    gaps = {k: v for k, v in rv["by_gap"].items() if k == "True" and v["trades"] >= 10 and v["expectancy_R"] < -0.5}
    ok = gate("gap_day_robustness", not gaps, "gap days ok" if not gaps else f"gap days lose: {gaps}") and ok
    nb = strat.neighbors(strategy, best["params"])[:8]
    pos = sum(ev(p, val)["metrics"]["expectancy_R"] > 0 for p in nb) if nb else 0
    ok = gate("parameter_stability", not nb or pos / len(nb) >= 0.5, f"{pos}/{len(nb)} neighbouring parameter sets are also profitable on validation") and ok
    if not ok:
        return finish("REJECTED", {"test_set": "not consulted (failed earlier gates)"})

    # ---- the single look at unseen data
    reused = holdout is None
    hd = holdout or ds
    period = sp["test"] if reused else hd.split(train=0.0, val=0.0)["test"]
    looks = int(journal.get("test_looks", 0)) + (1 if reused else 0)
    if reused:
        journal.set("test_looks", looks)
    rt, bt_base = ev(best["params"], period, hd), ev(base, period, hd)
    tm, tb = rt["metrics"], bt_base["metrics"]
    report.update({"test_set": "reused tail of development data" if reused else "fresh holdout", "test_looks": looks,
                   "test": {"candidate": _m(rt), "baseline": _m(bt_base)}})
    need = 0.0 + (0.01 * looks if reused else 0.0)
    ok = gate("test_sample", tm["trades"] >= 15, f"{tm['trades']} unseen trades (need 15)")
    ok = gate("test_profitable", tm["expectancy_R"] > need, f"unseen expectancy {tm['expectancy_R']:+.3f}R (needs > {need:.3f}R)") and ok
    ok = gate("test_not_worse_than_baseline", tm["expectancy_R"] >= tb["expectancy_R"] - 0.02,
              f"unseen {tm['expectancy_R']:+.3f}R vs baseline {tb['expectancy_R']:+.3f}R") and ok
    if not ok:
        return finish("REJECTED")
    if not apply:
        return finish("WOULD_PROMOTE")
    new = registry.promote(strategy, best["params"], {"train": report["candidate"]["train"], "validation": report["candidate"]["validation"],
                                                      "test": _m(rt), "baseline_test": _m(bt_base), "candidates_tested": n_tried},
                           f"validated: val {cm['expectancy_R']:+.3f}R, unseen {tm['expectancy_R']:+.3f}R, {n_tried} candidates tried")
    return finish("PROMOTED", {"to_version": new["version"]})


def monitor_live(registry: StrategyRegistry, trades: list[dict], strategy: str | None = None, min_trades: int = 20) -> dict:
    """Compare live paper trades of the current version against what its validation promised.
    Rolls back if the live results are significantly worse (one-sided, ~95%)."""
    strategy = strategy or registry.active_name()
    cur = registry.current(strategy)
    label = cur["label"]
    mine = [t for t in trades if (t.get("meta") or {}).get("strategy_version") == label]
    out = {"version": label, "live_trades": len(mine), "action": "none"}
    expected = ((cur["metrics"] or {}).get("test") or {}).get("expectancy_R")
    if cur["parent"] is None or expected is None or len(mine) < min_trades:
        out["detail"] = "not enough evidence yet" if len(mine) < min_trades else "initial version has no validation to compare with"
        return out
    rs = np.array([r_multiple(t) for t in mine])
    se = rs.std(ddof=1) / math.sqrt(len(rs))
    out.update({"live_expectancy_R": round(float(rs.mean()), 3), "validated_expectancy_R": expected, "se": round(float(se), 3)})
    if rs.mean() + 1.64 * se < expected:
        reason = f"live {rs.mean():+.2f}R (+/-{1.64 * se:.2f}) is significantly below the validated {expected:+.2f}R over {len(rs)} trades"
        back = registry.rollback(strategy, reason)
        out.update({"action": "rolled_back", "detail": reason, "restored": back["label"] if back else None})
    else:
        out["detail"] = "live results are consistent with validation"
    return out


# ---------------------------------------------------------------- glue
class Learner:
    """Attach to a broker (`broker.listeners.append(learner.on_trade)`)."""
    IMPROVE_AFTER_LOSSES = 8

    def __init__(self, journal: Journal | None = None):
        self.journal = journal or Journal()
        self.registry = StrategyRegistry(self.journal)

    def on_trade(self, trade: dict):
        m = trade.get("meta") or {}
        if m.get("analysis_id"):
            self.journal.record_outcome(m["analysis_id"], trade["exit_reason"] == "TARGET", "live", trade["closed_at"])
            self.journal.x("UPDATE decisions SET trade_id=? WHERE id=?", (trade["id"], m["analysis_id"]))
        if trade["net_pnl"] <= 0:
            self.journal.save_failure(analyze_failure(trade), "live")
            self.journal.set("losses_since_improve", int(self.journal.get("losses_since_improve", 0)) + 1)
            self._maybe_propose()

    def improvement_due(self) -> bool:
        return int(self.journal.get("losses_since_improve", 0)) >= self.IMPROVE_AFTER_LOSSES

    def _maybe_propose(self):
        agg = aggregate_failures(self.journal.failures("live", 200))
        notes = {"EVENT_GAP": ("Add an event/gap filter", "Several losses were stop-outs far beyond the stop price. Consider skipping entries near scheduled events and the first bars of the day (a rule change, so it needs human review)."),
                 "AGENT_OVERRULED": ("Re-weight overruled Bear warnings", "The Boss Judge approved trades despite verified Bear objections that later coincided with losses. Consider raising the weight of those objections."),
                 "PROB_OVERCONFIDENT": ("Recalibrate the Monte Carlo probabilities", "Claimed probabilities of reaching the target exceed what actually happened. Consider shrinking the edge drift or widening the volatility estimate."),
                 "LOGIC_ERROR": ("Investigate a possible logic error", "A trade failed an accounting/integrity check. A developer should review the order and P&L code path."),
                 "SR_MISJUDGED": ("Tighten the support/resistance room rule", "Losses often started within 1R of an opposing swing level. Consider requiring more clearance in the Technical engine.")}
        for code, info in agg["by_primary"].items():
            if code in notes and info["n"] >= 5:
                self.journal.propose(notes[code][0], notes[code][1], {"cause": code, **info})

    def seeds(self, source: str = "live") -> list[dict]:
        agg = aggregate_failures(self.journal.failures(source, 300))
        return [f["fix"] for f in agg["fixes"][:5]]

    def dashboard(self, trades: list[dict]) -> dict:
        wins = [t for t in trades if t["net_pnl"] > 0]
        losses = [t for t in trades if t["net_pnl"] <= 0]
        gw, gl = sum(t["net_pnl"] for t in wins), -sum(t["net_pnl"] for t in losses)
        by_ver = {}
        for t in trades:
            v = (t.get("meta") or {}).get("strategy_version") or "manual / unversioned"
            by_ver.setdefault(v, []).append(t)
        perf = [{"version": k, "trades": len(v), "win_rate": round(sum(t["net_pnl"] > 0 for t in v) / len(v), 3),
                 "expectancy_R": round(float(np.mean([r_multiple(t) for t in v])), 3), "net_pnl": round(sum(t["net_pnl"] for t in v), 2)} for k, v in by_ver.items()]
        imps = [{"ts": r[0], "strategy": r[1], "from": r[2], "to": r[3], "outcome": r[4], "report": json.loads(r[5])}
                for r in self.journal.q("SELECT ts,strategy,from_version,to_version,outcome,report FROM improvements ORDER BY id DESC LIMIT 30")]
        fails = self.journal.failures(None, 500)
        agg = aggregate_failures(fails)
        hist = self.registry.history()
        cur = self.registry.current()
        return {
            "totals": {"trades": len(trades), "wins": len(wins), "losses": len(losses),
                       "win_rate": round(len(wins) / len(trades), 4) if trades else 0.0,
                       "profit_factor": round(gw / gl, 3) if gl else None,
                       "avg_profit": round(gw / len(wins), 2) if wins else 0.0, "avg_loss": round(-gl / len(losses), 2) if losses else 0.0},
            "strategy_performance": perf, "agent_accuracy": self.journal.agent_accuracy(),
            "mistakes": {"count": agg["count"], "by_cause": agg["by_primary"], "suggested_fixes": agg["fixes"][:6],
                         "recent": [{"symbol": f["symbol"], "primary": f["primary"], "r": f["r"], "summary": f["summary"]} for f in fails[:8]]},
            "improvements": imps, "versions": hist, "current": {**cur, "strategy": self.registry.active_name()},
            "progress": [{"label": v["label"], "status": v["status"], "created": v["created"],
                          "validation_R": ((v["metrics"] or {}).get("validation") or {}).get("expectancy_R"),
                          "test_R": ((v["metrics"] or {}).get("test") or {}).get("expectancy_R")} for v in hist],
            "proposals": self.journal.proposals(), "losses_since_improve": int(self.journal.get("losses_since_improve", 0)),
            "improvement_due": self.improvement_due(),
        }
