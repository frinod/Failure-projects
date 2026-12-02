"""
app/agents/registry_status.py
=============================
Named-bot roster + live org-status for the Virtual Headquarters UI.

Maps the REAL analysis pipeline onto named "employee" bots across departments:

  Department              Bot          Backs onto (real code)
  ----------------------  -----------  ----------------------------------------
  Technical Analysis      ChartBot     analysis/technical (patterns, trendlines)
  Technical Analysis      CandleBot    analysis/technical/patterns (candles)
  Quant & Statistics      QuantBot     analysis/technical/indicators + quant/MC
  Research                NewsBot      news/engine (sentiment)
  Adjudication            BullBot      agents/debate BullAgent
  Adjudication            BearBot      agents/debate BearAgent
  Adjudication            JudgeBot     agents/debate BossJudgeAgent

Statuses are REAL: the pipeline records per-bot activity (see activity.py) and
this module reports it. The org snapshot also reflects the controller mode
(live vs time_machine vs idle).

"Hire Agent" honesty
--------------------
  hire(bot_type) registers an ADDITIONAL worker INSTANCE of a bot in this
  registry (the UI shows the increased count and it participates in the status
  view). It does NOT fork OS processes or spin up real parallel compute -- that
  would be a distributed-systems feature out of scope here. The control is real
  (state changes, persists for the session) but its effect is bookkeeping, not
  horizontal scaling. This is stated plainly in the API response.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List

from app.agents.activity import get_activity


# ── Static roster definition ────────────────────────────────────────────────

_ROSTER = [
    # (bot, department, role, upstream deps for data-flow edges)
    ("ChartBot", "Technical Analysis",
     "Chart patterns, trendlines, price-action mapping", []),
    ("CandleBot", "Technical Analysis",
     "Candlestick formations, wick lengths, volume shapes", []),
    ("QuantBot", "Quant & Statistics",
     "RSI/MACD/MAs, Monte Carlo odds, statistical probability", []),
    ("NewsBot", "Research",
     "Scrapes news feeds & filings for sentiment", []),
    ("BullBot", "Adjudication",
     "Argues FOR the trade from collected data", ["ChartBot", "CandleBot", "QuantBot", "NewsBot"]),
    ("BearBot", "Adjudication",
     "Argues AGAINST the trade, cites risks", ["ChartBot", "CandleBot", "QuantBot", "NewsBot"]),
    ("JudgeBot", "Adjudication",
     "Evaluates debate, verifies proofs, issues ruling", ["BullBot", "BearBot"]),
]

# Which named bot each activity key maps to.
_ACTIVITY_KEY = {
    "ChartBot": "technical", "CandleBot": "technical", "QuantBot": "quant",
    "NewsBot": "news", "BullBot": "bull", "BearBot": "bear", "JudgeBot": "judge",
}

_DEFAULT_STATUS = "idle"
# Extra hired worker instances: {bot_type: count}
_hired: Dict[str, int] = {}


@dataclass
class BotStatus:
    name: str
    department: str
    role: str
    status: str = _DEFAULT_STATUS
    last_active_s: float = 0.0        # seconds since last activity (big = idle)
    instances: int = 1
    upstream: List[str] = field(default_factory=list)
    bottleneck: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name, "department": self.department, "role": self.role,
            "status": self.status, "last_active_s": round(self.last_active_s, 1),
            "instances": self.instances, "upstream": self.upstream,
            "bottleneck": self.bottleneck,
        }


def hire(bot_type: str) -> Dict[str, Any]:
    """
    Register an additional worker instance of a bot. Honest bookkeeping only --
    see module docstring. Returns the new instance count + an honesty note.
    """
    names = {r[0] for r in _ROSTER}
    if bot_type not in names:
        return {"ok": False, "error": f"unknown bot '{bot_type}'",
                "valid": sorted(names)}
    _hired[bot_type] = _hired.get(bot_type, 0) + 1
    from app.agents.worker_pool import _SCAN_BOTS, get_worker_pool
    real_scaling = bot_type in _SCAN_BOTS
    pool_size = get_worker_pool().size if real_scaling else None
    return {
        "ok": True, "bot": bot_type,
        "instances": 1 + _hired[bot_type],
        "real_scaling": real_scaling,
        "pool_size": pool_size,
        "note": (f"Added a real worker to the scan pool (now {pool_size} workers); "
                 "the universe scan dispatches across them concurrently."
                 if real_scaling else
                 "Registered an additional instance of an adjudication bot "
                 "(bookkeeping; debate is sequential by design)."),
    }


def reset_hired() -> None:
    """Clear hired instances (used by tests)."""
    _hired.clear()


def hired_counts() -> Dict[str, int]:
    """Return the current {bot: extra_instance_count} map (for the worker pool)."""
    return dict(_hired)


def _bottleneck_flags(bots: List[BotStatus]) -> None:
    """
    Mark a bot as a bottleneck if it is actively working AND has been in that
    state notably longer than its peers (a simple, honest heuristic).
    """
    working = [b for b in bots if b.status not in ("idle",)]
    if len(working) < 2:
        return
    # "elapsed working" approximated by how recently it last reported activity:
    # a bot still 'analyzing' with the largest last_active_s is lagging.
    slowest = max(working, key=lambda b: b.last_active_s)
    if slowest.last_active_s > 2.0:   # still busy, oldest update -> lagging
        slowest.bottleneck = True


def get_agent_status(controller_mode: str = "idle") -> Dict[str, Any]:
    """Build the full org snapshot from real recorded activity."""
    activity = get_activity()
    now = time.time()
    bots: List[BotStatus] = []
    for name, dept, role, upstream in _ROSTER:
        key = _ACTIVITY_KEY[name]
        rec = activity.get(key)
        status = rec["status"] if rec else _DEFAULT_STATUS
        last = (now - rec["ts"]) if rec else 9999.0
        # A status older than ~30s is treated as idle again.
        if last > 30:
            status = _DEFAULT_STATUS
        bots.append(BotStatus(
            name=name, department=dept, role=role, status=status,
            last_active_s=last, instances=1 + _hired.get(name, 0),
            upstream=upstream))
    _bottleneck_flags(bots)

    # Group by department for the org chart.
    departments: Dict[str, List[Dict[str, Any]]] = {}
    for b in bots:
        departments.setdefault(b.department, []).append(b.to_dict())

    return {
        "controller_mode": controller_mode,
        "departments": departments,
        "bots": [b.to_dict() for b in bots],
        "data_flow": [
            {"from": up, "to": b.name}
            for b in bots for up in b.upstream
        ],
        "total_instances": sum(b.instances for b in bots),
        "generated_at": now,
    }
