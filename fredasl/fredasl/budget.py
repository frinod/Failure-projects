"""Budget: the AI may only ever deploy the amount the user enters, taken from the paper account. Cash-only (no leverage), whole shares, costs included."""
import math
from dataclasses import dataclass, asdict

from engine.costs import compute_costs
from engine.paper import RiskLimits

MIN_BUDGET = 500.0
MAX_BUDGET = 1e8
PAPER_ACCOUNT = 50000.0
MAX_COMPANIES = 5
SLICE_PER_COMPANY = 1000.0   # about this much per company, so small budgets still buy whole shares and costs stay small


@dataclass
class BudgetPlan:
    amount: float
    max_positions: int
    position_pct: float
    risk_pct: float
    daily_loss_pct: float

    @staticmethod
    def for_amount(amount: float) -> "BudgetPlan":
        amount = float(amount)
        if not (MIN_BUDGET <= amount <= MAX_BUDGET) or amount != amount:
            raise ValueError(f"budget must be between Rs {MIN_BUDGET:,.0f} and Rs {MAX_BUDGET:,.0f}")
        n = max(1, min(MAX_COMPANIES, int(amount // SLICE_PER_COMPANY)))
        return BudgetPlan(amount=round(amount, 2), max_positions=n, position_pct=min(0.95, round(1.0 / n, 3)),
                          risk_pct=0.02 if amount < 10000 else 0.01, daily_loss_pct=0.03)

    def risk_limits(self) -> RiskLimits:
        return RiskLimits(max_position_pct=self.position_pct, max_open_positions=self.max_positions,
                          max_daily_loss_pct=self.daily_loss_pct, max_risk_per_trade_pct=self.risk_pct, require_stop_loss=True)

    def as_dict(self):
        return asdict(self)


def round_trip_cost(price: float, qty: int, slippage_bps: float, side: str = "BUY") -> dict:
    """Total cost of entering and exiting `qty` shares intraday at `price`: statutory charges + adverse slippage both ways."""
    if qty <= 0:
        return {"charges": 0.0, "slippage": 0.0, "total": 0.0, "pct": 0.0}
    a, b = ("BUY", "SELL") if side == "BUY" else ("SELL", "BUY")
    ch = compute_costs(a, qty, price)["total"] + compute_costs(b, qty, price)["total"]
    sl = 2 * qty * price * slippage_bps / 1e4
    tot = ch + sl
    return {"charges": round(ch, 2), "slippage": round(sl, 2), "total": round(tot, 2), "pct": round(tot / (qty * price) * 100, 3)}


def viability(amount: float, price: float = 500.0, slippage_bps: float = 6.0) -> dict:
    """What a given budget can realistically do: how much of it can be deployed and the move needed just to break even."""
    plan = BudgetPlan.for_amount(amount)
    deploy = amount * plan.position_pct
    qty = max(int(math.floor(deploy / price)), 0)
    rt = round_trip_cost(price, qty, slippage_bps)
    return {"plan": plan.as_dict(), "example_price": price, "example_qty": qty, "deployable_per_trade": round(qty * price, 2),
            "round_trip_cost": rt, "break_even_move_pct": rt["pct"],
            "note": ("Costs are small in percentage terms only if trades are large enough; with a tiny budget one trade may be 1-2 shares "
                     "and rounding to whole shares dominates." if amount < 5000 else "")}
