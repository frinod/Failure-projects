"""Budget-capped AI auto-trader (paper only).

Pipeline per scan:  screener shortlist (bull / bear) -> 3-engine committee + Master Judge -> side-agreement gate -> cost gate
-> budget sizing -> paper order.  Every candidate, accepted or not, is written to the Order Block with the reason.
"""
from __future__ import annotations
import time
from collections import defaultdict

import numpy as np
import pandas as pd

from engine.master import Orchestrator, BUY, SELL
from engine.paper import PaperBroker, trade_stats
from . import budget as B
from .selfheal import Guard, Incidents, check_invariants

FIRST_SCAN_BAR, LAST_ENTRY_BAR, SCAN_EVERY, SQUARE_OFF_BAR = 6, 60, 3, 72
DEFAULT_STRATEGY = ("vote", {"min_vote": 4, "window": 6, "stop_atr": 1.5, "rr": 2.0, "min_adx": 0, "min_rel_vol": 0, "htf_filter": False})
MIN_REWARD_TO_COST = 3.0           # expected gross reward must be >= 3x the round-trip cost, or the trade is skipped


def fundamentals_of(u: dict) -> dict:
    """Company record -> committee fundamentals, or None when there are none so the fundamental engine abstains."""
    if u["data_source"] != "SIMULATED":
        return None
    return {"source": "SIMULATED", "revenue_growth_yoy": u["sales_growth_pct"], "profit_growth_yoy": u["profit_growth_pct"], "eps": u["eps"],
            "pe": u["pe"], "pb": u["pb"], "debt_to_equity": u["debt_equity"], "roe": u["roe"], "roce": u["roce"],
            "operating_cash_flow_positive": None, "promoter_holding": u["promoter_pct"],
            "promoter_holding_change_qoq": 0.0, "institutional_holding": None, "sector_pe": None, "events": []}


class AutoTrader:
    def __init__(self, world, screener, amount: float = 10000.0, strategy=DEFAULT_STRATEGY, orchestrator=None, shortlist: int = 6):
        self.w, self.scr = world, screener
        self.orch = orchestrator or Orchestrator()
        self.strategy = strategy
        self.strategy_label = None                 # e.g. 'vote@v3' (set by the Brain so live trades are attributed to a version)
        self.shortlist = shortlist
        self.inc = Incidents()
        self.guard = Guard(self.inc)
        self.enabled = True
        self.halt_reason = ""
        self.archive: list[dict] = []             # trades from earlier budgets
        self.pending_budget: float | None = None
        self.ob_archive: list[dict] = []          # earlier days' Order Block
        self.order_block: list[dict] = []         # every analysed candidate today (newest last)
        self.day_log: list[dict] = []
        self.traded_today: set = set()
        self.last_scan_bar = -99
        self.trade_listeners: list = []
        self.plan = B.BudgetPlan.for_amount(amount)
        self.start_balance = max(B.PAPER_ACCOUNT, self.plan.amount)
        self.realised_today = 0.0                  # across budget changes, unlike the per-budget broker
        self.broker = self._new_broker()
        self._index_day = None
        self._index_df = None

    # ------------------------------------------------------------ budget
    def _new_broker(self) -> PaperBroker:
        br = PaperBroker(capital=self.plan.amount, slippage_bps=6.0, risk=self.plan.risk_limits(), persist=False)
        for s, bps in zip(self.w.symbols, self.w.slip_bps):
            br.slip_by_symbol[s] = float(bps) / 10_000.0
        br.listeners.append(self._on_trade)
        return br

    def set_budget(self, amount: float) -> dict:
        """Validate and apply. If positions are open the change waits until the book is flat, so the cap is never broken mid-trade."""
        new = B.BudgetPlan.for_amount(amount)                    # raises ValueError for junk input
        balance = self.account_balance()
        if new.amount > balance:
            raise ValueError(f"budget cannot be more than the paper account balance of Rs {balance:,.2f}")
        if self.broker.positions:
            self.pending_budget = new.amount
            return {"applied": False, "pending": new.amount, "reason": "positions open; new budget starts when the book is flat"}
        self._apply(new)
        return {"applied": True, "plan": self.plan.as_dict()}

    def _apply(self, plan: B.BudgetPlan):
        self.archive.extend(self.broker.trades)
        self.plan = plan
        self.broker = self._new_broker()
        self.pending_budget = None
        self.traded_today = set()

    def deployable(self) -> float:
        """Budget left to commit. Uses exposure at cost, NOT cash: short-sale proceeds raise cash but are not extra buying power."""
        used = sum(p.qty * p.avg_price for p in self.broker.positions.values())
        return max(0.0, min(self.broker.cash, self.plan.amount - used))

    def open_pnl(self) -> float:
        if not self.broker.positions:                  # per-trade rounding must not show up as a few paise of phantom profit
            return 0.0
        return self.broker.equity() - self.plan.amount - sum(t["net_pnl"] for t in self.broker.trades)

    def today_pnl(self) -> float:
        """Today's profit after charges: closed trades plus what open positions are showing now."""
        return self.realised_today + self.open_pnl()

    def total_pnl(self) -> float:
        return sum(t["net_pnl"] for t in self.all_trades()) + self.open_pnl()

    def account_balance(self) -> float:
        return self.start_balance + self.total_pnl()

    def _on_trade(self, t: dict):
        self.realised_today += t["net_pnl"]
        for f in self.trade_listeners:
            self.guard.run("trade_listener", lambda f=f: f(t))
        if self.pending_budget and not self.broker.positions:
            self._apply(B.BudgetPlan.for_amount(self.pending_budget))

    # ------------------------------------------------------------ helpers
    def all_trades(self) -> list[dict]:
        return self.archive + self.broker.trades

    def _index(self):
        if self._index_day != self.w.today:
            big = self.w.tier == 0
            ratio = self.w.C[big] / self.w.C[big][:, :1]
            self._index_df = pd.DataFrame({"c": ratio.mean(0) * 100.0})
            self._index_day = self.w.today
        return self._index_df

    def _feed_prices(self):
        w, b = self.w, self.w.b - 1
        for sym in list(self.broker.positions):
            i = w.idx[sym]
            self.broker.on_bar(sym, float(w.bo[i, b]), float(w.bh[i, b]), float(w.bl[i, b]), float(w.bc[i, b]), self._ts())

    def _ts(self) -> float:
        from .simworld import bar_epoch
        return float(bar_epoch(self.w.today, max(self.w.b - 1, 0)))

    # ------------------------------------------------------------ one bar
    def on_bar(self) -> list[dict]:
        """Call right after world.step(). Returns Order Block records created on this bar."""
        out: list[dict] = []
        if self.w.b == 0:
            return out
        self.guard.run("price_feed", self._feed_prices)
        self.guard.run("snapshot", lambda: self.broker.snapshot(self._ts()))
        bad = check_invariants(self.broker, self.plan.amount)
        if bad:
            self._halt("invariant violated: " + "; ".join(bad[:3]))
        b = self.w.b
        if b >= SQUARE_OFF_BAR and self.broker.positions:
            self.guard.run("square_off", self._square_off)
        if (self.enabled and not self.broker.halted and FIRST_SCAN_BAR <= b <= LAST_ENTRY_BAR and (b - FIRST_SCAN_BAR) % SCAN_EVERY == 0
                and b != self.last_scan_bar):
            self.last_scan_bar = b
            out = self.guard.run("scan", self.scan_and_trade, default=[]) or []
        return out

    def _square_off(self):
        for sym in list(self.broker.positions):
            i = self.w.idx[sym]
            self.broker.mark(sym, float(self.w.last[i]), self._ts())
        self.broker.square_off_intraday()

    def _halt(self, reason: str):
        if not self.broker.halted:
            self.broker.halted, self.broker.halt_reason = True, reason
            self.halt_reason = reason
            self.inc.add("kill_switch", "invariants", reason, "critical")

    # ------------------------------------------------------------ scan
    def scan_and_trade(self) -> list[dict]:
        w = self.w
        scan = self.scr.scan()
        cap_px = self.plan.amount * self.plan.position_pct
        cands = []
        for side in ("bull", "bear"):
            cands += [(side, r) for r in self.scr.top(self.shortlist, side, max_price=cap_px, scan=scan)]
        recs = []
        for side, row in sorted(cands, key=lambda x: -abs(x[1]["net_score"])):
            sym = row["symbol"]
            if sym in self.broker.positions or sym in self.traded_today:
                continue
            recs.append(self._evaluate(side, row))
            if len(self.broker.positions) >= self.plan.max_positions:
                break
        self.order_block.extend(recs)
        self.order_block = self.order_block[-400:]
        return recs

    def _evaluate(self, side: str, row: dict, execute: bool = True) -> dict:
        w = self.w
        sym = row["symbol"]
        i = w.idx[sym]
        u = w.u[i]
        rec = {"ts": time.time(), "bar": w.b, "day": w.today.isoformat(), "symbol": sym, "name": row["name"], "screen_side": row["side"],
               "net_score": row["net_score"], "ltp": row["ltp"], "sector": row["sector"], "tier": row["tier"], "status": "REJECTED", "reasons": [],
               "factors": self.guard.run("explain", lambda: self.scr.explain(i), default=[])}
        self.broker.mark(sym, float(w.last[i]), self._ts())
        a = self.guard.run("analyze", lambda: self.orch.analyze(
            sym, w.frame_5m(i), fundamentals=fundamentals_of(u), broker=self.broker, market_live=w.market_live, data_fresh=w.data_fresh, index_df=self._index(),
            today=w.today.isoformat(), slippage_bps=float(w.slip_bps[i]), strategy_version=self.strategy_label or self.strategy[0], regime=w.regime, strategy=self.strategy))
        if a is None:
            rec["reasons"].append("analysis crashed - see Self-Heal incidents")
            return rec
        rec["decision"] = a["decision"]
        rec["analysis_id"] = a["id"]
        rec["summary"] = a.get("summary")
        rec["candidate"] = a.get("candidate")
        m = a.get("master")
        if m:
            rec["gates"] = [{"name": g["name"], "ok": bool(g["ok"]), "detail": g.get("detail") or g.get("label")} for g in m["verdict"]["gates"]]
            rec["verdicts"] = {k: v["verdict"]["decision"] for k, v in a["engines"].items()}
            rec["probability"] = m["rounds"][-1]["bull"].get("probability")
        if a["decision"] not in (BUY, SELL):
            rec["reasons"].append(f"committee decision: {a['decision']}")
            return rec
        want = "BUY" if side == "bull" else "SELL"
        if a["plan"]["side"] != want:
            rec["reasons"].append(f"side disagreement: screener says {row['side']}, committee wants {a['plan']['side']}")
            return rec
        plan = dict(a["plan"])
        px = float(w.last[i])
        one_company = min(self.deployable(), self.plan.amount * self.plan.position_pct)   # equal slice of the budget, not of what is left
        qty = int(min(plan["qty"], one_company // px))
        if qty < 1:
            rec["reasons"].append(f"budget too small for even one share at Rs {px:,.2f}")
            return rec
        cost = B.round_trip_cost(px, qty, float(w.slip_bps[i]), want)
        reward = abs(plan["target"] - plan["entry"]) * qty
        rec["cost"] = cost
        rec["expected_reward"] = round(reward, 2)
        if reward < MIN_REWARD_TO_COST * cost["total"]:
            rec["reasons"].append(f"costs eat the edge: reward Rs {reward:,.2f} < {MIN_REWARD_TO_COST}x cost Rs {cost['total']:,.2f}")
            return rec
        a["plan"]["qty"] = qty
        self.broker.mark(sym, px, self._ts())
        if not execute:
            rec.update(status="WOULD_TRADE", qty=qty, entry=plan["entry"], stop=plan["stop"], target=plan["target"], rr=plan.get("rr"))
            rec["reasons"].append("all gates passed (analysis only - no order placed)")
            return rec
        order, why = self.orch.execute(a, self.broker, meta_extra={"strategy_version": self.strategy_label or self.strategy[0], "budget": self.plan.amount, "screen_side": row["side"], "net_score": row["net_score"],
                                                                   "factors": rec["factors"][:6], "sector": row["sector"], "tier": row["tier"]})
        if order is None or order.status == "REJECTED":
            rec["reasons"].append(why if order is None else (order.reason or "rejected"))
            return rec
        rec.update(status="EXECUTED", qty=qty, entry=plan["entry"], stop=plan["stop"], target=plan["target"], rr=plan.get("rr"))
        rec["reasons"].append("all gates passed; paper order placed")
        self.traded_today.add(sym)
        return rec

    # ------------------------------------------------------------ day
    def finish_day(self):
        """Square off, final invariant check, roll the world to the next trading day."""
        while self.w.b < 75:
            self.w.step()
            self.on_bar()
        if self.broker.positions:
            self.guard.run("square_off", self._square_off)
        bad = check_invariants(self.broker, self.plan.amount)
        if bad:
            self._halt("end-of-day invariant: " + "; ".join(bad[:3]))
        rec = {"day": self.w.today.isoformat(), "regime": self.w.regime, "equity": round(self.broker.equity(), 2),
               "day_pnl": round(self.realised_today, 2), "trades": len(self.broker.trades)}
        self.day_log.append(rec)
        self.realised_today = 0.0
        self.w.end_day()
        self.broker.new_trading_day()
        self.ob_archive = (self.ob_archive + self.order_block)[-600:]
        self.order_block = []
        self.traded_today = set()
        self.last_scan_bar = -99
        if self.pending_budget and not self.broker.positions:
            self._apply(B.BudgetPlan.for_amount(self.pending_budget))
        return rec

    def run_day(self) -> dict:
        while self.w.step():
            self.on_bar()
        return self.finish_day()

    def analyze_only(self, symbol: str) -> dict:
        """Run the full committee on one company WITHOUT placing an order (used by the company page)."""
        i = self.w.idx[symbol]
        scan = self.scr.last_scan or self.scr.scan()
        row = self.scr.row(i, scan)
        side = "bull" if scan["net"][i] >= 0 else "bear"
        return self._evaluate(side, row, execute=False)

    def summary(self) -> dict:
        """Broker summary with the trade statistics widened to every budget; equity, cash and drawdown stay with the current budget."""
        return {**self.broker.summary(), **trade_stats(self.all_trades())}

    def portfolio(self) -> dict:
        s = self.summary()
        return {"budget": self.plan.amount, "plan": self.plan.as_dict(), "cash": round(self.broker.cash, 2), "equity": round(self.broker.equity(), 2),
                "pnl": round(self.broker.equity() - self.plan.amount, 2), "total_pnl": round(self.total_pnl(), 2), "today_pnl": round(self.today_pnl(), 2),
                "account_balance": round(self.account_balance(), 2), "positions": self.broker.positions_view(),
                "halted": self.broker.halted, "halt_reason": self.halt_reason, "pending_budget": self.pending_budget, "summary": s}
