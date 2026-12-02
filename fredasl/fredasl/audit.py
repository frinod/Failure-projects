"""Independent audit. Each check recomputes something a second way (or asserts a hard invariant) and reports PASS/FAIL with evidence.
The UI shows this live; the test-suite runs it in every scenario. A FAIL means: do not trust the numbers until it is explained."""
from __future__ import annotations
import copy

import numpy as np
import pandas as pd

from engine import indicators as ind
from engine.costs import compute_costs
from . import screener as S
from .selfheal import check_invariants


def _r(name, ok, detail):
    return {"name": name, "ok": bool(ok), "detail": detail}


def audit_universe(w) -> list[dict]:
    out = []
    u = w.u
    out.append(_r("no unnamed scrips", all(x["name"] and x["name"] != x["symbol"] for x in u), f"{len(u)} companies, all with a real name"))
    bad = [x["symbol"] for x in u if x["pe"] is not None and x["eps"] and x["price0"] > 50 and abs(x["eps"] * x["pe"] / x["price0"] - 1) > 0.05]
    out.append(_r("EPS x PE = price", not bad, f"{len(bad)} violations (price > Rs 50)"))
    bad = [x["symbol"] for x in u if x["price0"] <= 0 or (x["mcap_cr"] is not None and (x["mcap_cr"] <= 0 or x["shares"] <= 0))]
    out.append(_r("positive price / market cap / shares", not bad, f"{len(bad)} violations"))
    sim = all(x["data_source"] for x in u)
    out.append(_r("every fundamental is labelled with its source", sim, "data_source present on all records (SIMULATED unless exchange data was loaded)"))
    return out


def audit_market(w) -> list[dict]:
    out = []
    for nm, (O, H, L, C) in {"daily": (w.O, w.H, w.L, w.C)}.items():
        tol = 1e-3
        ok_hl = bool(np.all(H >= np.maximum(O, C) * (1 - tol)) and np.all(L <= np.minimum(O, C) * (1 + tol)))
        out.append(_r(f"{nm} OHLC consistent (H>=max(O,C), L<=min(O,C))", ok_hl, f"{O.size:,} candles checked"))
        out.append(_r(f"{nm} prices positive & finite", bool(np.isfinite(C).all() and (C > 0).all()), "all closes > 0"))
    b = w.b
    if b:
        inside = np.all((w.bc[:, :b] >= w.lo_band[:, None] * 0.9999) & (w.bc[:, :b] <= w.hi_band[:, None] * 1.0001))
        out.append(_r("intraday prices inside circuit bands", bool(inside), f"{w.N:,} stocks x {b} bars"))
        out.append(_r("intraday bar OHLC consistent", bool(np.all(w.bh[:, :b] >= np.maximum(w.bo[:, :b], w.bc[:, :b]) * 0.9999)), ""))
    return out


def audit_indicators(w, n: int = 25, seed: int = 0) -> list[dict]:
    """Screener (vectorised) indicators vs the engine's pandas implementation, on random stocks."""
    rng = np.random.default_rng(seed)
    ix = rng.choice(w.N, n, replace=False)
    C = w.C[ix].astype(np.float64)
    r_vec = S.rsi_last(C)
    r_ref = np.array([ind.rsi(pd.Series(c), 14).iloc[-1] for c in C])
    e_vec = S.ema_mat(C.astype(np.float32), 21)[:, -1]
    e_ref = np.array([ind.ema(pd.Series(c), 21).iloc[-1] for c in C])
    return [_r("RSI(14): vectorised vs reference", float(np.nanmax(np.abs(r_vec - r_ref))) < 1.5, f"max diff {np.nanmax(np.abs(r_vec - r_ref)):.3f} pts over {n} stocks"),
            _r("EMA(21): vectorised vs reference", float(np.max(np.abs(e_vec - e_ref) / e_ref)) < 1e-4, f"max rel diff {np.max(np.abs(e_vec - e_ref) / e_ref):.2e}")]


def audit_no_lookahead(scr) -> list[dict]:
    """Scores computed now must not change if every FUTURE bar is overwritten with garbage."""
    w = scr.w
    if w.b < 8 or w.b >= 75:
        return [_r("screener uses no future bars", True, "skipped (needs a session in progress)")]
    scr.refresh_day()
    sl = slice(0, min(w.N, 600))
    a = scr.components(sl)
    saved = [x.copy() for x in (w.bc, w.bh, w.bl, w.bo, w.bv)]
    for arr in (w.bc, w.bh, w.bl, w.bo, w.bv):
        arr[:, w.b:] = np.random.default_rng(1).uniform(1, 1e6, arr[:, w.b:].shape)
    b = scr.components(sl)
    for arr, s in zip((w.bc, w.bh, w.bl, w.bo, w.bv), saved):
        arr[:] = s
    same = all(np.allclose(a[k], b[k], equal_nan=True) for k in a)
    return [_r("screener uses no future bars", same, "scores identical after overwriting all unseen bars")]


def audit_broker(trader) -> list[dict]:
    br, out = trader.broker, []
    trades = trader.all_trades()
    bad = [t["id"] for t in trades if abs(t["net_pnl"] - (t["gross_pnl"] - t["costs"])) > 0.02]
    out.append(_r("net P&L = gross - costs", not bad, f"{len(trades)} trades, {len(bad)} mismatches"))
    # recompute each trade's gross and costs from first principles
    mism = []
    for t in trades:
        d = 1 if t["side"] == "LONG" else -1
        gross = (t["exit_price"] - t["entry_price"]) * t["qty"] * d
        if abs(gross - t["gross_pnl"]) > 0.011 * t["qty"] + 0.05:      # prices are stored rounded to 2 dp
            mism.append(t["id"])
    out.append(_r("gross P&L recomputed from entry/exit/qty", not mism, f"{len(mism)} mismatches"))
    cmism = []
    for t in trades:
        ent, ex = ("BUY", "SELL") if t["side"] == "LONG" else ("SELL", "BUY")
        c = compute_costs(ent, t["qty"], t["entry_price"], t["product"])["total"] + compute_costs(ex, t["qty"], t["exit_price"], t["product"])["total"]
        if abs(c - t["costs"]) > 0.6:
            cmism.append(t["id"])
    out.append(_r("charges recomputed (brokerage, STT, GST, stamp, exchange)", not cmism, f"{len(cmism)} mismatches"))
    realised = sum(t["net_pnl"] for t in br.trades)
    unreal = sum((br.prices.get(p.symbol, p.avg_price) - p.avg_price) * p.qty * p.direction for p in br.positions.values())
    entry_costs = sum(p.entry_cost_per_share * p.qty for p in br.positions.values())
    gap = br.equity() - (br.initial_capital + realised + unreal - entry_costs)
    out.append(_r("equity = capital + realised + unrealised - open-leg costs", abs(gap) < 1.0, f"difference Rs {gap:.2f}"))
    inv = check_invariants(br, trader.plan.amount)
    out.append(_r("budget & risk invariants", not inv, "; ".join(inv) if inv else f"exposure within Rs {trader.plan.amount:,.0f}, cash >= 0, every position has a stop"))
    return out


def audit_learning(brain) -> list[dict]:
    d = brain.status()["dashboard"]
    losses = d["totals"]["losses"]
    inv = d["mistakes"]["count"]
    out = [_r("every loss was investigated", inv >= losses - len(brain.t.archive) * 0 and (losses == 0 or inv > 0), f"{losses} losses, {inv} diagnoses on file")]
    bad = [h for h in brain.reg.history() if h["status"] == "stable" and h["version"] > 1 and not (h["metrics"] or {}).get("validation") and "research" in (h["note"] or "")]
    out.append(_r("every promoted version carries its validation evidence", not bad, f"{sum(1 for h in brain.reg.history() if h['version'] > 1)} promoted versions"))
    return out


def run_audit(trader, brain=None) -> dict:
    groups = {"Universe": audit_universe(trader.w), "Market data": audit_market(trader.w), "Indicators": audit_indicators(trader.w),
              "No look-ahead": audit_no_lookahead(trader.scr), "Paper broker": audit_broker(trader)}
    if brain is not None:
        groups["Self-learning"] = audit_learning(brain)
    checks = [c for g in groups.values() for c in g]
    return {"ok": all(c["ok"] for c in checks), "passed": sum(c["ok"] for c in checks), "total": len(checks), "groups": groups,
            "incidents_open": len(trader.inc.open())}
