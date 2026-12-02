"""Indian equity (NSE/BSE cash segment) transaction cost model.

All rates are configurable because brokerage plans, exchange fees and
taxes change over time. The defaults are approximate figures for NSE cash
equity and MUST be checked against your broker's contract note before you
trust P&L numbers to the rupee.
"""
from dataclasses import dataclass


@dataclass
class CostConfig:
    # Brokerage: intraday = min(flat, pct * turnover); delivery = delivery_pct * turnover
    intraday_brokerage_flat: float = 20.0
    intraday_brokerage_pct: float = 0.0003      # 0.03 %
    delivery_brokerage_pct: float = 0.0         # many brokers charge zero
    # Securities Transaction Tax
    stt_delivery_pct: float = 0.001             # 0.1 % on both buy and sell
    stt_intraday_sell_pct: float = 0.00025      # 0.025 % on sell side only
    # Exchange transaction charge (NSE equity cash)
    exchange_txn_pct: float = 0.0000297
    # SEBI turnover fee (Rs 10 per crore)
    sebi_pct: float = 0.000001
    # Stamp duty, buy side only
    stamp_delivery_pct: float = 0.00015
    stamp_intraday_pct: float = 0.00003
    # GST on brokerage + exchange charges + SEBI fee
    gst_pct: float = 0.18


DEFAULT_COSTS = CostConfig()


def compute_costs(side: str, qty: int, price: float, product: str = "MIS",
                  cfg: CostConfig = DEFAULT_COSTS) -> dict:
    """Costs for ONE leg (a single buy or sell).

    side: "BUY" or "SELL"; product: "MIS" (intraday) or "CNC" (delivery).
    """
    side = side.upper()
    product = product.upper()
    turnover = qty * price

    if product == "MIS":
        brokerage = min(cfg.intraday_brokerage_flat, cfg.intraday_brokerage_pct * turnover)
        stt = cfg.stt_intraday_sell_pct * turnover if side == "SELL" else 0.0
        stamp = cfg.stamp_intraday_pct * turnover if side == "BUY" else 0.0
    else:
        brokerage = cfg.delivery_brokerage_pct * turnover
        stt = cfg.stt_delivery_pct * turnover
        stamp = cfg.stamp_delivery_pct * turnover if side == "BUY" else 0.0

    exchange = cfg.exchange_txn_pct * turnover
    sebi = cfg.sebi_pct * turnover
    gst = cfg.gst_pct * (brokerage + exchange + sebi)
    total = brokerage + stt + exchange + sebi + stamp + gst
    return {
        "turnover": round(turnover, 2),
        "brokerage": round(brokerage, 4),
        "stt": round(stt, 4),
        "exchange": round(exchange, 4),
        "sebi": round(sebi, 4),
        "stamp": round(stamp, 4),
        "gst": round(gst, 4),
        "total": round(total, 4),
    }
