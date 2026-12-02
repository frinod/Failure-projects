"""Company universe: 13k+ NSE/BSE listed names (from the supplied universe.json) + deterministic SIMULATED fundamentals.

Names / symbols / BSE codes come from your file. Everything numeric (price, market cap, PE, ...) is SIMULATED
(deterministic per symbol) because no licensed data feed is connected. Sector labels in the source file were unreliable
(10k "Diversified", 2.6k "Information Technology" incl. Reliance), so only a curated map is trusted; the rest is "Unclassified".
"""
from __future__ import annotations
import hashlib
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(HERE, "data", "universe_raw.json")

# symbol: (sector, approx price used ONLY as a simulation starting point)
CURATED = {
    "RELIANCE": ("Energy", 1450), "TCS": ("IT", 3300), "HDFCBANK": ("Banks", 1000), "INFY": ("IT", 1550), "ICICIBANK": ("Banks", 1350),
    "SBIN": ("Banks", 850), "BHARTIARTL": ("Telecom", 1900), "ITC": ("FMCG", 420), "LT": ("Infra", 3600), "HINDUNILVR": ("FMCG", 2400),
    "KOTAKBANK": ("Banks", 1800), "AXISBANK": ("Banks", 1150), "BAJFINANCE": ("Financials", 900), "MARUTI": ("Auto", 12500),
    "SUNPHARMA": ("Pharma", 1700), "TITAN": ("Consumer", 3400), "ASIANPAINT": ("Consumer", 2400), "ULTRACEMCO": ("Materials", 11500),
    "NESTLEIND": ("FMCG", 2300), "WIPRO": ("IT", 260), "HCLTECH": ("IT", 1600), "TECHM": ("IT", 1600), "POWERGRID": ("Power", 300),
    "NTPC": ("Power", 340), "ONGC": ("Energy", 250), "COALINDIA": ("Energy", 400), "TATAMOTORS": ("Auto", 700), "TATASTEEL": ("Metals", 150),
    "JSWSTEEL": ("Metals", 1000), "HINDALCO": ("Metals", 700), "ADANIENT": ("Infra", 2400), "ADANIPORTS": ("Infra", 1350),
    "BAJAJFINSV": ("Financials", 1900), "BAJAJ-AUTO": ("Auto", 9000), "M&M": ("Auto", 3000), "EICHERMOT": ("Auto", 5500),
    "HEROMOTOCO": ("Auto", 4500), "DRREDDY": ("Pharma", 1250), "CIPLA": ("Pharma", 1500), "DIVISLAB": ("Pharma", 6000),
    "APOLLOHOSP": ("Healthcare", 7000), "GRASIM": ("Materials", 2700), "BPCL": ("Energy", 330), "IOC": ("Energy", 150),
    "INDUSINDBK": ("Banks", 900), "SBILIFE": ("Financials", 1800), "HDFCLIFE": ("Financials", 750), "BRITANNIA": ("FMCG", 5400),
    "TATACONSUM": ("FMCG", 1100), "SHRIRAMFIN": ("Financials", 650), "TRENT": ("Consumer", 5500), "BEL": ("Defence", 400),
    "HAL": ("Defence", 4500), "DLF": ("Realty", 800), "PIDILITIND": ("Materials", 3000), "SIEMENS": ("Infra", 3200),
    "VEDL": ("Metals", 480), "ZOMATO": ("Consumer", 250), "IRCTC": ("Consumer", 750), "PNB": ("Banks", 110), "BANKBARODA": ("Banks", 250),
    "CANBK": ("Banks", 115), "IDFCFIRSTB": ("Banks", 70), "YESBANK": ("Banks", 20), "SAIL": ("Metals", 120), "NHPC": ("Power", 85),
    "TATAPOWER": ("Power", 390), "GAIL": ("Energy", 190), "HINDPETRO": ("Energy", 400), "RECLTD": ("Financials", 500), "PFC": ("Financials", 450),
    "VBL": ("FMCG", 550), "DABUR": ("FMCG", 520), "GODREJCP": ("FMCG", 1200), "MARICO": ("FMCG", 680), "COLPAL": ("FMCG", 2800),
    "LUPIN": ("Pharma", 2000), "AUROPHARMA": ("Pharma", 1200), "TORNTPHARM": ("Pharma", 3300), "ZYDUSLIFE": ("Pharma", 950),
    "BIOCON": ("Pharma", 350), "MPHASIS": ("IT", 2800), "COFORGE": ("IT", 1800), "PERSISTENT": ("IT", 5500), "LTIM": ("IT", 5500),
    "INDIGO": ("Aviation", 4800), "TVSMOTOR": ("Auto", 2600), "ASHOKLEY": ("Auto", 220), "BOSCHLTD": ("Auto", 32000),
    "CHOLAFIN": ("Financials", 1500), "MUTHOOTFIN": ("Financials", 2200), "ICICIPRULI": ("Financials", 650), "LICI": ("Financials", 900),
    "ABB": ("Infra", 5800), "CUMMINSIND": ("Infra", 3500), "HAVELLS": ("Consumer", 1500), "VOLTAS": ("Consumer", 1500),
    "NMDC": ("Metals", 75), "JINDALSTEL": ("Metals", 1000), "AMBUJACEM": ("Materials", 550), "SHREECEM": ("Materials", 26000),
    "ACC": ("Materials", 1900), "GODREJPROP": ("Realty", 2600), "OBEROIRLTY": ("Realty", 1800), "PRESTIGE": ("Realty", 1700),
}
SECTORS = sorted({v[0] for v in CURATED.values()} | {"Unclassified"})
TIERS = ["large_cap", "mid_cap", "small_cap", "micro_cap", "nano_cap", "penny"]
# tier -> (annual vol, slippage bps, median turnover Cr/day)
TIER_PARAMS = {"large_cap": (0.24, 3, 400.0), "mid_cap": (0.32, 6, 40.0), "small_cap": (0.40, 12, 6.0),
               "micro_cap": (0.50, 25, 0.8), "nano_cap": (0.62, 50, 0.1), "penny": (0.78, 80, 0.02)}


def seed_of(symbol: str, salt: str = "") -> int:
    return int.from_bytes(hashlib.blake2b((symbol + "|" + salt).encode(), digest_size=8).digest(), "little")


def _rng(symbol, salt=""):
    return np.random.default_rng(seed_of(symbol, salt))


def _pick_tier(symbol):
    u = _rng(symbol, "tier").random()
    for t, c in (("mid_cap", .07), ("small_cap", .30), ("micro_cap", .60), ("nano_cap", .88), ("penny", 1.0)):
        if u < c:
            return t


def _is_company(s: dict) -> bool:
    """The source lists ~10.6k BSE scrips whose 'company name' is just their code (bonds, ETFs, SME/unverified lines).
    They cannot be verified as operating companies, so they are kept out of the tradable company universe."""
    sym, name = (s.get("symbol") or "").strip().upper(), (s.get("company_name") or "").strip().upper()
    return bool(sym) and bool(name) and name != sym


def other_scrips(path: str = RAW) -> list[dict]:
    raw = json.load(open(path))["stocks"]
    return [{"symbol": s["symbol"], "bse_code": s.get("bse_code"), "exchange": s.get("exchange")} for s in raw if not _is_company(s)]


def load_universe(path: str = RAW) -> list[dict]:
    raw = json.load(open(path))["stocks"]
    seen, out = set(), []
    for s in raw:
        sym = (s.get("symbol") or "").strip().upper()
        if not sym or sym in seen or not _is_company(s):
            continue
        seen.add(sym)
        cur = CURATED.get(sym)
        tier = "large_cap" if cur else _pick_tier(sym)
        r = _rng(sym, "fund")
        vol_a, slip, med_turn = TIER_PARAMS[tier]
        if cur:
            price = float(cur[1]) * float(np.exp(r.normal(0, .02)))
            mcap = float(np.exp(r.uniform(np.log(40000), np.log(1800000))))
        else:
            lo, hi, plo, phi = {"mid_cap": (5000, 20000, 250, 4000), "small_cap": (500, 5000, 80, 1500), "micro_cap": (100, 500, 25, 400),
                                "nano_cap": (10, 100, 8, 150), "penny": (1, 10, 0.8, 9.9)}[tier]
            mcap = float(np.exp(r.uniform(np.log(lo), np.log(hi))))
            price = float(np.exp(r.uniform(np.log(plo), np.log(phi))))
        if tier == "penny":
            price = min(price, 9.9)
        price = round(max(price, 0.5), 2)
        shares = mcap * 1e7 / price
        turnover = float(med_turn * np.exp(r.normal(0, .7)))            # Cr per day
        loss_making = (not cur) and (tier in ("penny", "nano_cap") and r.random() < .38) or (tier in ("micro_cap", "small_cap") and r.random() < .18) or r.random() < .05
        pe = None if loss_making else float(np.clip(np.exp(r.normal({"large_cap": 3.2, "mid_cap": 3.1, "small_cap": 2.9}.get(tier, 2.7), .35 if cur else .55)), 3, 250))
        eps = None if pe is None else round(price / pe, 2)
        bv = round(price / float(np.clip(np.exp(r.normal(.7, .6)), .2, 25)), 2)
        roe = float(np.clip(r.normal(14, 9), -25, 45)) if pe else float(np.clip(r.normal(-6, 6), -40, 3))
        out.append({
            "symbol": sym, "name": s.get("company_name") or sym, "exchange": s.get("exchange") or "NSE", "bse_code": s.get("bse_code"),
            "sector": cur[0] if cur else "Unclassified", "sector_verified": bool(cur), "tier": tier, "curated": bool(cur),
            "price0": price, "mcap_cr": round(mcap, 1), "shares": shares, "turnover_cr": turnover, "slippage_bps": slip, "annual_vol": vol_a,
            "pe": None if pe is None else round(pe, 1), "eps": eps, "pb": round(price / bv, 2), "book_value": bv,
            "roe": round(roe, 1), "roce": round(roe * r.uniform(.8, 1.3), 1), "debt_equity": round(float(np.clip(np.exp(r.normal(-.6, 1)), 0, 6)), 2),
            "div_yield": round(float(r.uniform(0, 3.2)) if (pe and r.random() < .55) else 0.0, 2),
            "promoter_pct": round(float(np.clip(r.normal(52, 17), 0, 90)), 1), "sales_growth_pct": round(float(r.normal(11, 14)), 1),
            "profit_growth_pct": round(float(r.normal(9, 30)), 1), "face_value": int(r.choice([1, 2, 5, 10], p=[.25, .2, .15, .4])),
            "beta": round(float(np.clip({"large_cap": .95, "mid_cap": 1.05, "small_cap": 1.15}.get(tier, 1.3) + r.normal(0, .2), .3, 2.2)), 2),
            "data_source": "SIMULATED",
        })
    return out
