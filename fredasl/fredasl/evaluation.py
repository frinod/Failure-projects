"""Evaluation engine: metrics, parameter-sensitivity heatmap and weakness detection (idea images 2 and 3)."""
from __future__ import annotations
import numpy as np

from engine import backtest as bt
from engine.learning import _m


def sensitivity_heatmap(ds, strategy: str, base: dict, period, symbols=None, stops=(1.0, 1.5, 2.0, 2.5), rrs=(1.5, 2.0, 3.0)) -> dict:
    """Expectancy (R) for each stop_atr x rr cell. A robust strategy is good across a neighbourhood, not at one lucky cell."""
    grid, trades = [], []
    for s in stops:
        row, trow = [], []
        for r in rrs:
            m = _m(bt.evaluate(ds, strategy, {**base, "stop_atr": s, "rr": r}, period, symbols))
            row.append(round(m["expectancy_R"], 3))
            trow.append(m["trades"])
        grid.append(row)
        trades.append(trow)
    g = np.array(grid)
    pos = float((g > 0).mean())
    return {"x_label": "reward:risk", "x": list(rrs), "y_label": "stop (ATR)", "y": list(stops), "expectancy_R": grid, "trades": trades,
            "share_positive": round(pos, 2), "best": float(g.max()), "worst": float(g.min()),
            "verdict": ("robust" if pos >= 0.75 else "fragile" if pos <= 0.25 else "mixed") + f": {pos:.0%} of cells have positive expectancy"}


def detect_weaknesses(trades: list[dict], min_n: int = 15, z: float = 2.0) -> list[dict]:
    """Slice trades by regime / tier / hour / side / exit reason. Flag slices that are significantly worse than the rest."""
    if len(trades) < 2 * min_n:
        return []
    R = np.array([bt.r_multiple(t) for t in trades])
    def slices(t):
        m = t.get("meta") or {}
        return {"regime": m.get("regime"), "tier": m.get("tier"), "side": t.get("side"), "exit": t.get("exit_reason"),
                "sector": m.get("sector"), "hour": None}
    out = []
    for key in ("regime", "tier", "side", "exit", "sector"):
        groups = {}
        for t, r in zip(trades, R):
            v = slices(t)[key]
            if v is not None:
                groups.setdefault(str(v), []).append(r)
        for v, rs in groups.items():
            rest = np.array([r for t, r in zip(trades, R) if str(slices(t)[key]) != v])
            if len(rs) < min_n or len(rest) < min_n:
                continue
            rs = np.array(rs)
            se = np.sqrt(rs.var(ddof=1) / len(rs) + rest.var(ddof=1) / len(rest))
            t_stat = (rs.mean() - rest.mean()) / se if se > 0 else 0.0
            if key == "exit":                  # exit reason is an outcome, not a cause; skip
                continue
            if t_stat <= -z:
                out.append({"dimension": key, "value": v, "trades": len(rs), "expectancy_R": round(float(rs.mean()), 3),
                            "rest_R": round(float(rest.mean()), 3), "t": round(float(t_stat), 2),
                            "action": f"Consider avoiding {key} = {v} (significantly worse than the rest, t={t_stat:.1f})."})
    return sorted(out, key=lambda x: x["t"])
