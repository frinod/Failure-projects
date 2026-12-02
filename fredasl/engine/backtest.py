"""Backtester built on the SAME PaperBroker used for live paper trading, so
costs, slippage, stop / target logic and risk limits are identical.

Rules that keep results honest:
  * signals are computed at bar close, entries fill on the NEXT bar's open
  * stops are tested before targets inside a bar; gaps fill at the open
  * intraday only: every trade is closed by the end of its day
  * train / validation / test splits are by time, never shuffled
"""
from __future__ import annotations
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import strategies as strat
from .data import tag_regimes, gap_days
from .paper import PaperBroker, RejectedOrder, RiskLimits

IST = "Asia/Kolkata"


# ---------------------------------------------------------------- metrics
def r_multiple(t: dict) -> float:
    risk = abs(t["entry_price"] - (t.get("initial_stop") or t["entry_price"])) * t["qty"]
    return t["net_pnl"] / risk if risk > 0 else 0.0


def compute_metrics(trades: list[dict], daily: pd.Series | None, capital: float) -> dict:
    n = len(trades)
    wins = [t for t in trades if t["net_pnl"] > 0]
    losses = [t for t in trades if t["net_pnl"] <= 0]
    gw, gl = sum(t["net_pnl"] for t in wins), -sum(t["net_pnl"] for t in losses)
    rs = [r_multiple(t) for t in trades]
    m = {"trades": n, "wins": len(wins), "win_rate": len(wins) / n if n else 0.0,
         "profit_factor": (gw / gl if gl > 0 else (float("inf") if gw > 0 else 0.0)),
         "expectancy": (gw - gl) / n if n else 0.0, "expectancy_R": float(np.mean(rs)) if rs else 0.0,
         "avg_win": gw / len(wins) if wins else 0.0, "avg_loss": -gl / len(losses) if losses else 0.0,
         "net_pnl": gw - gl, "total_costs": sum(t["costs"] for t in trades),
         "avg_bars": float(np.mean([t["bars_held"] for t in trades])) if trades else 0.0}
    m["return_pct"] = m["net_pnl"] / capital * 100
    if daily is not None and len(daily) > 1:
        curve = daily.cumsum().values
        peak = np.maximum.accumulate(np.concatenate([[0.0], curve]))[1:]
        m["max_dd_pct"] = float(((peak - curve).max()) * 100)
        sd = daily.std()
        m["sharpe"] = float(daily.mean() / sd * np.sqrt(252)) if sd > 0 else 0.0
    else:
        m["max_dd_pct"], m["sharpe"] = 0.0, 0.0
    return m


def score(m: dict, min_trades: int = 30) -> float:
    """Robust objective: rewards expectancy and sample size, punishes drawdown.
    Thin samples score -inf so the optimiser cannot 'win' on a handful of trades."""
    if m["trades"] < min_trades:
        return float("-inf")
    return m["expectancy_R"] * np.sqrt(min(m["trades"], 400)) - 0.05 * m["max_dd_pct"]


# ---------------------------------------------------------------- single instrument
@dataclass
class BTResult:
    symbol: str
    trades: list
    daily: pd.Series
    metrics: dict


def day_index(df: pd.DataFrame):
    dayid, uniq = pd.factorize(df["day"])
    bounds = np.flatnonzero(np.diff(dayid) != 0)
    ends = np.append(bounds, len(df) - 1)
    starts = np.insert(bounds + 1, 0, 0)
    return dayid, uniq, np.repeat(ends, ends - starts + 1)


def run_backtest(df: pd.DataFrame, name: str, params: dict, start: int = 0, end: int | None = None,
                 symbol: str = "X", capital: float = 1_000_000.0, slippage_bps: float = 5.0,
                 risk: RiskLimits | None = None, sig: dict | None = None,
                 regime_by_day: pd.Series | None = None) -> BTResult:
    n = len(df)
    end = n if end is None else min(end, n)
    sig = sig or strat.prepare(name, params, df)
    p = sig["params"]
    o, h, l, c, t = (df[k].values for k in ("o", "h", "l", "c", "t"))
    days = df["day"].values
    dayid, _, day_end = day_index(df)
    broker = PaperBroker(capital, slippage_bps, risk, persist=False)
    broker.mark(symbol, float(o[start]), float(t[start]))
    side_arr, atr = sig["side"], sig["atr"]
    idxs = np.flatnonzero(side_arr[start:max(start, end - 1)]) + start
    next_free, cur_day = start, None
    for i in idxs:
        if i < next_free:
            continue
        j = i + 1
        if dayid[j] != dayid[i] or j >= end:
            continue
        if dayid[j] != cur_day:
            broker.new_trading_day()
            cur_day = dayid[j]
        side = int(side_arr[i])
        a = float(atr[i])
        entry_ref = float(o[j])
        stop = entry_ref - side * p["stop_atr"] * a
        target = entry_ref + side * p["rr"] * p["stop_atr"] * a
        broker.mark(symbol, entry_ref, float(t[j]))
        qty = broker.size_for_risk(symbol, entry_ref, stop)
        if qty <= 0:
            continue
        meta = {"source": "backtest", "strategy": name, "signal_bar": int(i), "side": side,
                "rel_vol": _f(sig["rel_vol"][i]), "adx": _f(sig["adx"][i]), "rsi": _f(sig["rsi"][i]), "atr": a,
                "stop_atr": p["stop_atr"], "htf_aligned": bool(sig["htf_up"][i] == (side > 0)),
                "regime": (str(regime_by_day.get(days[j], "sideways")) if regime_by_day is not None else None)}
        try:
            broker.place_order(symbol, "BUY" if side > 0 else "SELL", qty, stop_loss=stop, target=target,
                               trail_pct=(p["trail_atr"] * a / entry_ref if p["trail_atr"] else None), meta=meta)
        except RejectedOrder:
            continue
        m = j
        for m in range(j, int(day_end[j]) + 1):
            broker.on_bar(symbol, float(o[m]), float(h[m]), float(l[m]), float(c[m]), float(t[m]))
            if symbol not in broker.positions:
                break
            if m - j + 1 >= p["max_hold"]:
                broker.close_position(symbol, "TIME_STOP")
                break
        else:
            if symbol in broker.positions:
                broker.close_position(symbol, "SQUARE_OFF")
        next_free = m + 1
    trades = broker.trades
    all_days = pd.unique(days[start:end])
    pnl = pd.Series(0.0, index=all_days)
    for tr in trades:
        d = pd.Timestamp(tr["closed_at"], unit="s", tz="UTC").tz_convert(IST).strftime("%Y-%m-%d")
        if d in pnl.index:
            pnl[d] += tr["net_pnl"] / capital
    for tr in trades:
        tr["symbol"] = symbol
    return BTResult(symbol, trades, pnl, compute_metrics(trades, pnl, capital))


def _f(x):
    return None if x is None or not np.isfinite(x) else float(x)


# ---------------------------------------------------------------- universe
class Dataset:
    """Holds history per symbol with precomputed regimes, plus time-based splits."""

    def __init__(self, data: dict[str, pd.DataFrame]):
        self.data = data
        self.regimes = {s: tag_regimes(df) for s, df in data.items()}
        self.gaps = {s: gap_days(df) for s, df in data.items()}
        first = next(iter(data.values()))
        self.days = list(pd.unique(first["day"]))

    def split(self, train=0.6, val=0.2) -> dict[str, tuple[int, int]]:
        """Day-index ranges (lo, hi) for train / validation / test, in time order."""
        nd = len(self.days)
        a, b = int(nd * train), int(nd * (train + val))
        return {"train": (0, a), "validation": (a, b), "test": (b, nd)}

    def bounds(self, df: pd.DataFrame, lo_day: int, hi_day: int) -> tuple[int, int]:
        d0, d1 = self.days[lo_day], self.days[min(hi_day, len(self.days)) - 1]
        idx = np.flatnonzero(((df["day"] >= d0) & (df["day"] <= d1)).values)
        return (int(idx[0]), int(idx[-1]) + 1) if len(idx) else (0, 0)


def evaluate(ds: Dataset, name: str, params: dict, period: tuple[int, int], symbols: list[str] | None = None,
             capital: float = 1_000_000.0, slippage_bps: float = 5.0, risk: RiskLimits | None = None) -> dict:
    """Run one strategy version over several symbols for a day range and pool the results."""
    syms = [s for s in (symbols or ds.data) if s not in ("NIFTY 50", "BANKNIFTY", "SENSEX")]
    results, trades, dailies = {}, [], []
    for s in syms:
        df = ds.data[s]
        a, b = ds.bounds(df, *period)
        if b - a < 100:
            continue
        r = run_backtest(df, name, params, a, b, s, capital, slippage_bps, risk, regime_by_day=ds.regimes[s])
        gp = ds.gaps[s]
        for tr in r.trades:
            tr["gap_day"] = bool(gp.get(pd.Timestamp(tr["opened_at"], unit="s", tz="UTC").tz_convert(IST).strftime("%Y-%m-%d"), False))
        results[s] = r.metrics
        trades += r.trades
        dailies.append(r.daily)
    daily = pd.concat(dailies, axis=1).fillna(0).mean(axis=1) if dailies else pd.Series(dtype=float)
    pooled = compute_metrics(trades, daily, capital)
    pooled["return_pct"] = float(np.mean([m["return_pct"] for m in results.values()])) if results else 0.0
    return {"metrics": pooled, "by_symbol": results, "by_regime": by_group(trades, "regime"),
            "by_gap": by_group(trades, "gap_day"), "trades": trades, "daily": daily}


def by_group(trades: list[dict], key: str) -> dict:
    groups: dict = {}
    for t in trades:
        k = t.get("meta", {}).get(key) if key == "regime" else t.get(key)
        groups.setdefault(str(k), []).append(t)
    out = {}
    for k, ts in groups.items():
        rs = [r_multiple(t) for t in ts]
        out[k] = {"trades": len(ts), "win_rate": sum(t["net_pnl"] > 0 for t in ts) / len(ts),
                  "expectancy_R": float(np.mean(rs)), "net_pnl": sum(t["net_pnl"] for t in ts)}
    return out


def optimize(ds: Dataset, name: str, period: tuple[int, int], base: dict, n_candidates: int = 20,
             seed: int = 0, symbols: list[str] | None = None, min_trades: int = 30) -> list[dict]:
    """Random search + local refinement on ONE period. Returns candidates sorted by score.
    Every candidate tested is counted so callers can correct for multiple testing."""
    rng = np.random.default_rng(seed)
    seen, out = set(), []

    def run(p):
        key = repr(sorted(p.items()))
        if key in seen:
            return
        seen.add(key)
        r = evaluate(ds, name, p, period, symbols)
        out.append({"params": p, "metrics": r["metrics"], "score": score(r["metrics"], min_trades)})

    run(dict(base))
    for _ in range(n_candidates):
        run(strat.random_params(name, rng, base))
    out.sort(key=lambda x: -x["score"])
    if out and out[0]["score"] > float("-inf"):        # local refinement around the best
        for nb in strat.neighbors(name, out[0]["params"])[:8]:
            run(nb)
        out.sort(key=lambda x: -x["score"])
    return out


# ---------------------------------------------------------------- Monte Carlo on realised trades
def bootstrap_paths(pnl: list[float], capital: float, sims: int = 2000, seed: int = 0) -> dict:
    """Resample realised trade P&L with replacement to see the spread of outcomes."""
    if len(pnl) < 5:
        return {"sims": 0}
    rng = np.random.default_rng(seed)
    arr = np.array(pnl)
    draws = rng.choice(arr, size=(sims, len(arr)), replace=True)
    curves = np.cumsum(draws, axis=1)
    final = curves[:, -1]
    peak = np.maximum.accumulate(np.concatenate([np.zeros((sims, 1)), curves], axis=1), axis=1)[:, 1:]
    dd = ((peak - curves).max(axis=1)) / capital * 100
    return {"sims": sims, "p_profit": float((final > 0).mean()), "final_p5": float(np.percentile(final, 5)),
            "final_p50": float(np.percentile(final, 50)), "final_p95": float(np.percentile(final, 95)),
            "max_dd_p50_pct": float(np.percentile(dd, 50)), "max_dd_p95_pct": float(np.percentile(dd, 95))}
