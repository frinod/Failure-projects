"""Weekend / off-hours 'Time Machine'.

When the market is closed the system does not sit idle. It
  1. REPLAYS past sessions through the full committee (no look-ahead: the committee only sees bars up to the decision
     bar; the outcome is simulated on later bars) and records every agent's probability against what happened,
  2. runs failure analysis on replayed losses,
  3. runs the controlled improvement pipeline (train / validation / unseen test) and checks live versions for rollback,
  4. writes a next-session preparation report.

It never places orders and never touches the live paper account.
"""
from __future__ import annotations
import time
from datetime import datetime

import numpy as np

from . import analysis as A
from . import learning as L
from .costs import compute_costs
from .market import IST, market_status, next_open, load_calendar


def simulate_outcome(df, i: int, cand: dict, qty: int = 100, slippage_bps: float = 5.0) -> dict:
    """Enter at the open of bar i+1, exit at stop/target (stop first if both hit in one bar) or at the day's last bar."""
    d = 1 if cand["side"] == "LONG" else -1
    day = df["day"].values
    if i + 1 >= len(df) or day[i + 1] != day[i]:
        return None
    o, h, l, c = (df[k].values for k in ("o", "h", "l", "c"))
    entry = o[i + 1] * (1 + d * slippage_bps / 1e4)
    risk = abs(cand["entry"] - cand["stop"])
    stop, target = entry - d * risk, entry + d * abs(cand["target"] - cand["entry"])
    hi, lo, j, reason, exit_p = entry, entry, i + 1, "EOD", None
    while j < len(df) and day[j] == day[i]:
        hi, lo = max(hi, h[j]), min(lo, l[j])
        s_hit = l[j] <= stop if d > 0 else h[j] >= stop
        t_hit = h[j] >= target if d > 0 else l[j] <= target
        if s_hit:
            exit_p, reason = (min(stop, o[j]) if d > 0 else max(stop, o[j])) if j > i + 1 else stop, "STOP_LOSS"
            break
        if t_hit:
            exit_p, reason = target, "TARGET"
            break
        j += 1
    if exit_p is None:
        j -= 1
        exit_p = c[j]
    exit_p = exit_p * (1 - d * slippage_bps / 1e4) if reason != "TARGET" else exit_p
    gross = d * (exit_p - entry) * qty
    sides = ("BUY", "SELL") if d > 0 else ("SELL", "BUY")
    costs = compute_costs(sides[0], qty, entry)["total"] + compute_costs(sides[1], qty, exit_p)["total"]
    return {"entry_price": float(entry), "exit_price": float(exit_p), "exit_reason": reason, "gross_pnl": float(gross), "costs": float(costs),
            "net_pnl": float(gross - costs), "bars_held": int(j - i), "hit_target": reason == "TARGET", "stop": float(stop), "target": float(target),
            "hi": float(hi), "lo": float(lo)}


def replay(ds, orchestrator, journal, strategy: tuple, symbols: list[str], day_range: tuple[int, int], step: int = 5,
           max_analyses: int = 150, regimes=True, progress=None) -> dict:
    """Replay sessions [lo, hi) of dataset `ds`. Samples every `step`-th bar of each session."""
    rng = np.random.default_rng(0)
    stats = {"analyses": 0, "candidates": 0, "approved": 0, "rejected": 0, "approved_net": 0.0, "rejected_would_net": 0.0,
             "approved_wins": 0, "rejected_would_win": 0, "failures": 0}
    failures = []
    pool = []
    for s in symbols:
        df = ds.data[s]
        a, b = ds.bounds(df, *day_range)
        pool += [(s, i) for i in range(max(a, 260), b - 1, step)]
    if len(pool) > max_analyses:
        pool = [pool[k] for k in sorted(rng.choice(len(pool), max_analyses, replace=False))]
    for n, (s, i) in enumerate(pool):
        df = ds.data[s]
        sub = df.iloc[:i + 1]                              # the committee sees nothing after bar i
        day = str(df["day"].iloc[i])
        reg = None
        try:
            reg = str(ds.regimes[s].get(day))
        except Exception:
            pass
        a = orchestrator.analyze(s, sub, strategy=strategy, market_live=True, data_fresh=True, strategy_version=f"{strategy[0]}@replay", regime=reg)
        stats["analyses"] += 1
        if a["candidate"] is None:
            continue
        stats["candidates"] += 1
        out = simulate_outcome(df, i, a["candidate"])
        if out is None:
            continue
        journal.log_decision(a)
        journal.record_outcome(a["id"], out["hit_target"], "replay")
        approved = a["decision"] in ("APPROVE BUY", "APPROVE SELL")
        if approved:
            stats["approved"] += 1
            stats["approved_net"] += out["net_pnl"]
            stats["approved_wins"] += out["net_pnl"] > 0
            if out["net_pnl"] <= 0:
                from .master import compact
                t = {"id": a["id"], "symbol": s, "side": a["candidate"]["side"], "qty": 100, "product": "MIS", "opened_at": 0, "closed_at": 1,
                     "initial_stop": out["stop"], "stop_loss": out["stop"], "target": out["target"], "entry_extreme_hi": out["hi"],
                     "entry_extreme_lo": out["lo"], "meta": compact(a), **{k: out[k] for k in ("entry_price", "exit_price", "exit_reason", "gross_pnl", "costs", "net_pnl", "bars_held")}}
                fut = df["c"].values[i + 1 + out["bars_held"]: i + 1 + out["bars_held"] + 24].tolist()
                fa = L.analyze_failure(t, fut)
                journal.save_failure(fa, "replay")
                failures.append(fa)
                stats["failures"] += 1
        else:
            stats["rejected"] += 1
            stats["rejected_would_net"] += out["net_pnl"]
            stats["rejected_would_win"] += out["net_pnl"] > 0
        if progress:
            progress(n + 1, len(pool))
    stats["approved_net"] = round(stats["approved_net"], 2)
    stats["rejected_would_net"] = round(stats["rejected_would_net"], 2)
    stats["approved_win_rate"] = round(stats["approved_wins"] / stats["approved"], 3) if stats["approved"] else None
    stats["rejected_win_rate"] = round(stats["rejected_would_win"] / stats["rejected"], 3) if stats["rejected"] else None
    # Did the committee add value? Compare average net P&L per trade between what it approved and what it rejected.
    ap = stats["approved_net"] / stats["approved"] if stats["approved"] else None
    rj = stats["rejected_would_net"] / stats["rejected"] if stats["rejected"] else None
    stats["avg_net_approved"] = None if ap is None else round(ap, 2)
    stats["avg_net_rejected"] = None if rj is None else round(rj, 2)
    stats["committee_adds_value"] = None if ap is None or rj is None or stats["approved"] < 15 else bool(ap > rj)
    return {"stats": stats, "failures": failures}


class TimeMachine:
    STEPS = ["market status", "historical replay", "failure analysis", "strategy improvement", "live version check", "preparation report"]

    def __init__(self, learner: L.Learner, orchestrator, get_dataset, get_live_trades, calendar=None):
        self.learner, self.orch = learner, orchestrator
        self.get_dataset, self.get_live_trades = get_dataset, get_live_trades
        self.calendar = calendar
        self.state = {"running": False, "step": None, "done": [], "progress": 0.0, "started": None, "finished": None, "error": None}
        self.last_report = learner.journal.get("last_prep_report")

    def status(self):
        return {**self.state, "market": market_status(calendar=self.calendar), "last_report": self.last_report}

    def should_run(self, now=None) -> bool:
        ms = market_status(now, self.calendar)
        return not ms["is_live"] and ms["state"] in ("CLOSED", "POST_CLOSE") and not self.state["running"]

    def run(self, now: datetime | None = None, force: bool = False, replay_days: int = 20, max_analyses: int = 120,
            improve_strategies: list[str] | None = None, symbols: list[str] | None = None) -> dict:
        """Full off-hours cycle. Refuses to run while the market is live unless force=True (used by tests)."""
        now = now or datetime.now(IST)
        ms = market_status(now, self.calendar)
        if ms["is_live"] and not force:
            return {"ran": False, "reason": f"Market is {ms['state']}; the Time Machine only runs when the market is closed."}
        st = self.state
        st.update({"running": True, "done": [], "progress": 0.0, "started": time.time(), "error": None})
        j = self.learner.journal
        rep = {"generated": now.isoformat(), "market": ms, "steps": {}}
        try:
            def step(name):
                st["step"] = name
                st["progress"] = len(st["done"]) / len(self.STEPS)

            def done(name):
                st["done"].append(name)

            step("market status")
            done("market status")
            ds = self.get_dataset()
            syms = symbols or [s for s in ds.data if s not in ("NIFTY 50", "BANKNIFTY", "SENSEX")][:6]
            nd = len(ds.days)
            strat_name = self.learner.registry.active_name()
            cur = self.learner.registry.current(strat_name)

            step("historical replay")
            r = replay(ds, self.orch, j, (strat_name, cur["params"]), syms, (max(0, nd - replay_days), nd), max_analyses=max_analyses)
            rep["steps"]["replay"] = r["stats"]
            done("historical replay")

            step("failure analysis")
            agg = L.aggregate_failures(j.failures("replay", 300))
            rep["steps"]["failure_analysis"] = agg
            done("failure analysis")

            step("strategy improvement")
            seeds = [f["fix"] for f in agg["fixes"][:5]]
            imps = []
            for name in (improve_strategies if improve_strategies is not None else [strat_name]):
                imps.append(L.improve(ds, j, self.learner.registry, name, seeds=seeds if name == strat_name else None, symbols=syms, n_random=16))
            rep["steps"]["improvement"] = [{"strategy": i["strategy"], "outcome": i["outcome"], "to_version": i.get("to_version"),
                                            "failed_gates": [g["name"] for g in i["gates"] if not g["ok"]]} for i in imps]
            j.set("losses_since_improve", 0)
            done("strategy improvement")

            step("live version check")
            mon = L.monitor_live(self.learner.registry, self.get_live_trades(), strat_name)
            rep["steps"]["monitor"] = mon
            done("live version check")

            step("preparation report")
            rep["prep"] = prep_report(self.learner, ms, self.calendar, now, rep)
            done("preparation report")
            rep["ran"] = True
            j.set("last_prep_report", rep)
            self.last_report = rep
            return rep
        except Exception as e:
            st["error"] = repr(e)
            raise
        finally:
            st.update({"running": False, "step": None, "progress": 1.0 if not st["error"] else st["progress"], "finished": time.time()})


def prep_report(learner, ms, calendar, now, tm_report=None) -> dict:
    cal = calendar if calendar is not None else load_calendar()
    nxt = next_open(now, cal)
    cur = learner.registry.current()
    acc = learner.journal.agent_accuracy()
    warnings = []
    if not cal.get("holidays"):
        warnings.append("data/holidays.json has no holidays: the system may think the market is open on an exchange holiday. Fill it from the official NSE circular.")
    for a in acc:
        if a["n"] >= 30 and a["skill"] is not None and a["skill"] < 0:
            warnings.append(f"{a['agent']}'s probabilities are worse than guessing the base rate (skill {a['skill']}); treat its confidence with suspicion.")
    pend = learner.journal.proposals("pending")
    if pend:
        warnings.append(f"{len(pend)} proposal(s) are waiting for human review.")
    return {"next_open": nxt.isoformat(), "active_strategy": cur["label"], "params": cur["params"],
            "agent_skill": [{"agent": a["agent"], "n": a["n"], "skill": a["skill"]} for a in acc],
            "focus": [f"{k}: {v['n']} replayed losses (avg {v['avg_r']}R)" for k, v in list(((tm_report or {}).get("steps", {}).get("failure_analysis") or {}).get("by_primary", {}).items())[:3]],
            "warnings": warnings, "disclaimer": "Paper-trading simulation on synthetic/sample data unless you connect real data. Not financial advice."}


# ---------------------------------------------------------------- daily / monthly reports
def trade_report(trades: list[dict], title: str) -> dict:
    from .backtest import r_multiple
    if not trades:
        return {"title": title, "trades": 0}
    pnl = np.array([t["net_pnl"] for t in trades])
    rs = np.array([r_multiple(t) for t in trades])
    eq = np.cumsum(pnl)
    dd = float((np.maximum.accumulate(np.maximum(eq, 0)) - eq).max())
    by_sym = {}
    for t in trades:
        by_sym[t["symbol"]] = by_sym.get(t["symbol"], 0.0) + t["net_pnl"]
    gw, gl = pnl[pnl > 0].sum(), -pnl[pnl <= 0].sum()
    return {"title": title, "trades": len(trades), "net_pnl": round(float(pnl.sum()), 2), "costs": round(sum(t["costs"] for t in trades), 2),
            "win_rate": round(float((pnl > 0).mean()), 3), "profit_factor": round(float(gw / gl), 2) if gl else None,
            "expectancy_R": round(float(rs.mean()), 3), "max_drawdown": round(dd, 2),
            "best": max(trades, key=lambda t: t["net_pnl"])["symbol"], "worst": min(trades, key=lambda t: t["net_pnl"])["symbol"],
            "by_symbol": {k: round(v, 2) for k, v in sorted(by_sym.items(), key=lambda kv: -kv[1])}}


def _day(t):
    return datetime.fromtimestamp(t["closed_at"], IST).strftime("%Y-%m-%d")


def daily_report(trades, day: str | None = None):
    day = day or datetime.now(IST).strftime("%Y-%m-%d")
    return {**trade_report([t for t in trades if _day(t) == day], f"Daily report {day}"), "day": day}


def monthly_report(trades, month: str | None = None):
    month = month or datetime.now(IST).strftime("%Y-%m")
    return {**trade_report([t for t in trades if _day(t).startswith(month)], f"Monthly report {month}"), "month": month}
