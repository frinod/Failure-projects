"""AI Research Agent: hypothesis -> implement -> review -> backtest V1 vs V2 -> accept / reject.

A hypothesis is a plain-English idea turned into a SAFE expression rule (engine.exprlang: whitelisted functions, no eval). It is
added as an extra confirmation filter to the live strategy (V2) and compared with the unchanged strategy (V1):
  1. implement : the expression must parse and produce signals on real data
  2. review    : a look-ahead audit recomputes the rule on truncated history; any difference means it peeks at the future -> rejected
  3. backtest  : train + validation, then ONE look at the untouched test period for the finalist only
  4. gates     : needs enough trades, a real improvement larger than a multiple-testing margin, and no damage on the test period
Nothing is promoted on a hunch; every hypothesis, accepted or not, is recorded with its numbers.
"""
from __future__ import annotations
import json
import math
import time

import numpy as np
import pandas as pd

from engine import backtest as bt
from engine import exprlang
from engine.learning import _m

HYPOTHESES = [
    {"id": "H_ADX", "cause": "WEAK_TREND", "text": "Only trade when trend strength is real (ADX > 20).", "long": "adx(14) > 20", "short": "adx(14) > 20"},
    {"id": "H_EMA50", "cause": "COUNTER_TREND", "text": "Longs only above the 50-bar EMA, shorts only below.", "long": "c > ema(c, 50)", "short": "c < ema(c, 50)"},
    {"id": "H_VWAP", "cause": "COUNTER_TREND", "text": "Longs only above VWAP, shorts only below.", "long": "c > vwap()", "short": "c < vwap()"},
    {"id": "H_RSI_ROOM", "cause": "ENTRY_EXTENDED", "text": "Do not chase: skip longs with RSI > 68 and shorts with RSI < 32.", "long": "rsi(c, 14) < 68", "short": "rsi(c, 14) > 32"},
    {"id": "H_NOT_STRETCHED", "cause": "ENTRY_EXTENDED", "text": "Entry must be within 1.5 ATR of the 21-bar EMA.", "long": "abs(c - ema(c, 21)) < 1.5 * atr(14)", "short": "abs(c - ema(c, 21)) < 1.5 * atr(14)"},
    {"id": "H_VOLUME", "cause": "VOLUME_WEAK", "text": "Require volume at least equal to its 20-bar average.", "long": "relvol(20) > 1.0", "short": "relvol(20) > 1.0"},
    {"id": "H_VOL_EXPANSION", "cause": "TECH_WRONG", "text": "Require expanding volatility (ATR5 > ATR20).", "long": "atr(5) > atr(20)", "short": "atr(5) > atr(20)"},
]


def build_dataset(world, n_symbols: int = 36, days: int = 30) -> bt.Dataset:
    """Research data: a stratified sample of liquid names, 5-minute bars for the last `days` sessions.
    NOTE: past intraday paths are deterministic bridges between the simulated daily OHLC, so results describe the simulator."""
    rng = np.random.default_rng(world.seed + 7)
    ok = np.flatnonzero((world.turnover >= 1.0) & (world.price0 >= 20))
    pick = []
    for tier in sorted(set(world.tier[ok])):
        pool = ok[world.tier[ok] == tier]
        pick += list(rng.choice(pool, size=min(len(pool), max(2, n_symbols // 6)), replace=False))
    data = {}
    for i in pick[:n_symbols]:
        parts = [world.bridge_day(int(i), di) for di in range(world.D - days, world.D)]
        data[world.symbols[int(i)]] = pd.concat(parts, ignore_index=True)
    return bt.Dataset(data)


def lookahead_audit(expr: str, df: pd.DataFrame, probes: int = 10, seed: int = 0) -> dict:
    """A rule must give the same answer on bar i whether or not later bars exist."""
    full = exprlang.signal_array(expr, df)
    rng = np.random.default_rng(seed)
    idx = rng.integers(300, len(df), size=probes)
    bad = []
    for i in idx:
        part = exprlang.signal_array(expr, df.iloc[: i + 1].reset_index(drop=True))
        if bool(part[-1]) != bool(full[i]):
            bad.append(int(i))
    return {"ok": not bad, "probes": probes, "mismatches": bad}


def _implement(h: dict, df: pd.DataFrame) -> dict:
    out = {"ok": True, "issues": []}
    for k in ("long", "short"):
        try:
            sig = exprlang.signal_array(h[k], df)
            if sig.sum() == 0 or sig.mean() > 0.995:
                out["issues"].append(f"{k} rule is {'never' if sig.sum() == 0 else 'always'} true - it filters nothing useful")
        except Exception as e:                                   # noqa: BLE001
            out["issues"].append(f"{k} rule does not parse: {e}")
    out["ok"] = not out["issues"]
    return out


class Researcher:
    def __init__(self, journal, registry, min_val_trades: int = 20):
        self.j, self.reg, self.min_val = journal, registry, min_val_trades
        self.log: list[dict] = []

    def prioritise(self, causes: dict | None) -> list[dict]:
        causes = causes or {}
        return sorted(HYPOTHESES, key=lambda h: -causes.get(h["cause"], {}).get("n", 0))

    def cycle(self, ds: bt.Dataset, strategy: str, causes: dict | None = None, apply: bool = True, symbols=None) -> dict:
        t0 = time.time()
        cur = self.reg.current(strategy)
        base = dict(cur["params"])
        sp = ds.split()
        sample = next(iter(ds.data.values()))
        hyps = [h for h in self.prioritise(causes) if h["id"] not in (base.get("rules_applied") or [])]
        v1_tr, v1_va, v1_te = (bt.evaluate(ds, strategy, base, sp[k], symbols) for k in ("train", "validation", "test"))
        rep = {"strategy": strategy, "from_version": cur["version"], "v1": {"train": _m(v1_tr), "validation": _m(v1_va)}, "hypotheses": [], "outcome": None}
        margin = 0.03 + 0.02 * math.log(max(len(hyps), 2))
        rep["required_margin_R"] = round(margin, 3)
        finalists = []
        for h in hyps:
            row = {"id": h["id"], "text": h["text"], "cause": h["cause"], "status": "rejected", "why": ""}
            rep["hypotheses"].append(row)
            imp = _implement(h, sample)
            if not imp["ok"]:
                row["why"] = "implementation: " + "; ".join(imp["issues"])
                continue
            audits = [lookahead_audit(h[k], sample) for k in ("long", "short")]
            if not all(a["ok"] for a in audits):
                row["why"] = "review: rule looks ahead (not allowed)"
                continue
            p2 = {**base, "filter_long": h["long"], "filter_short": h["short"], "rules_applied": list(base.get("rules_applied") or []) + [h["id"]]}
            r_tr, r_va = bt.evaluate(ds, strategy, p2, sp["train"], symbols), bt.evaluate(ds, strategy, p2, sp["validation"], symbols)
            m_tr, m_va = _m(r_tr), _m(r_va)
            row.update(v2={"train": m_tr, "validation": m_va})
            gain = m_va["expectancy_R"] - _m(v1_va)["expectancy_R"]
            row["validation_gain_R"] = round(gain, 3)
            if m_va["trades"] < self.min_val:
                row["why"] = f"only {m_va['trades']} validation trades (< {self.min_val}): not enough evidence"
            elif gain <= margin:
                row["why"] = f"validation gain {gain:+.3f}R does not beat the {margin:.3f}R multiple-testing margin"
            elif m_tr["expectancy_R"] < _m(v1_tr)["expectancy_R"]:
                row["why"] = "worse than V1 on the training period (inconsistent)"
            else:
                row["status"] = "finalist"
                finalists.append((gain, h, p2, row))
        if not finalists:
            rep["outcome"] = "NO_CHANGE"
            rep["reason"] = "No hypothesis cleared the evidence gates. The current version stays."
        else:
            finalists.sort(key=lambda x: -x[0])
            gain, h, p2, row = finalists[0]
            r_te = bt.evaluate(ds, strategy, p2, sp["test"], symbols)             # the single look at unseen data
            m_te, b_te = _m(r_te), _m(v1_te)
            row["test"] = {"v1": b_te, "v2": m_te}
            if m_te["trades"] >= 8 and m_te["expectancy_R"] >= b_te["expectancy_R"]:
                row["status"] = "accepted"
                rep["outcome"] = "PROMOTED" if apply else "WOULD_PROMOTE"
                if apply:
                    new = self.reg.promote(strategy, p2, {"validation": row["v2"]["validation"], "test": m_te}, f"research {h['id']}: {h['text']}")
                    rep["to_version"] = new["version"]
            else:
                row["status"] = "rejected"
                row["why"] = f"failed the untouched test period (V2 {m_te['expectancy_R']:+.3f}R on {m_te['trades']} trades vs V1 {b_te['expectancy_R']:+.3f}R)"
                rep["outcome"] = "NO_CHANGE"
                rep["reason"] = "Best candidate did not hold up on unseen data."
            for g, hh, _, rw in finalists[1:]:
                rw["status"], rw["why"] = "rejected", "a better finalist was chosen (only one change at a time)"
        rep["elapsed_s"] = round(time.time() - t0, 1)
        self.j.x("INSERT INTO improvements (ts,strategy,from_version,to_version,outcome,report) VALUES (?,?,?,?,?,?)",
                 (time.time(), strategy, cur["version"], rep.get("to_version"), "RESEARCH_" + rep["outcome"], json.dumps(rep, default=str)))
        self.log.append(rep)
        return rep
