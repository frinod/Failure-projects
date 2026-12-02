import copy
import datetime as dt

import numpy as np
import pytest

from engine import analysis as A
from engine.data import FundamentalsStore, generate_universe
from engine.debate import APPROVED, IMPROVE, NEED_MORE, REJECTED, Argument, Claim
from engine.master import BUY, REJECT, SELL, WAIT, MORE, Orchestrator, compact
from engine.paper import PaperBroker


@pytest.fixture(scope="module")
def edge_universe():
    return generate_universe(days=40, seed=3, edge=0.35)


@pytest.fixture(scope="module")
def flat_universe():
    return generate_universe(days=40, seed=3, edge=0.0)


def slices(df, step=41, start=400):
    for end in range(start, len(df) - 1, step):
        yield end, df.iloc[:end].reset_index(drop=True)


def find_approval(universe, symbols=("RELIANCE", "TCS", "SBIN", "INFY", "ITC", "LT", "ICICIBANK"), **kw):
    """Return (analysis, df, broker, orchestrator) for the first approved candidate."""
    fund = FundamentalsStore.placeholder()
    for sym in symbols:
        full, idx = universe[sym], universe["NIFTY 50"]
        for end, df in slices(full, 23):
            b = PaperBroker(persist=False)
            b.mark(sym, float(df.c.iloc[-1]), float(df.t.iloc[-1]))
            o = Orchestrator()
            a = o.analyze(sym, df, fundamentals=fund.get(sym), broker=b, market_live=True, data_fresh=True,
                          index_df=idx.iloc[:end], **kw)
            if a["decision"] in (BUY, SELL):
                return a, df, b, o, fund, idx.iloc[:end]
    pytest.skip("no approved setup in this sample")


# ------------------------------------------------------------------ debate integrity
def test_cited_numbers_verify_against_raw_bars(edge_universe):
    """Across many analyses the independent recomputation must agree with what agents cite."""
    bad = 0
    for sym in ("RELIANCE", "TCS"):
        for end, df in slices(edge_universe[sym], 97):
            cand = A.make_candidate(df)
            if not cand:
                continue
            for E in (A.TechnicalEngine(), A.QuantEngine()):
                rec = E.run(sym, df, {"candidate": cand, "size": 100})
                for r in rec["rounds"]:
                    bad += len(r["verdict"]["incorrect"])
    assert bad == 0


def test_judge_catches_tampered_evidence(edge_universe):
    sym = "RELIANCE"
    for end, df in slices(edge_universe[sym], 29):
        cand = A.make_candidate(df)
        if not cand:
            continue
        E = A.TechnicalEngine()
        facts = E.facts(df, {})
        bull = E.bull(facts, cand, {}, 1)
        bear = E.bear(facts, cand, bull, {}, 1)
        victim = next((c for c in bull.claims if "adx14" in c.evidence), None)
        if victim is None:
            continue
        victim.evidence["adx14"] = victim.evidence["adx14"] + 10        # an agent "hallucinates" a number
        truth = E.recompute(df, {}, cand, facts)
        v = E.judge(1, facts, cand, bull, bear, truth, {}, final_round=True)
        assert victim.status == "incorrect"
        assert v.decision == IMPROVE and victim.id in [i["claim"] for i in v.incorrect]
        return
    pytest.skip("no ADX claim found")


def test_persuasive_bull_alone_cannot_force_approval(edge_universe):
    """A pile of verified bull claims does not beat an unrebutted verified critical bear claim."""
    sym = "RELIANCE"
    for end, df in slices(edge_universe[sym], 29):
        cand = A.make_candidate(df)
        if not cand:
            continue
        E = A.TechnicalEngine()
        facts = E.facts(df, {})
        truth = E.recompute(df, {}, cand, facts)
        bull = Argument("b", "bull", [Claim(f"x{i}", "strong", 0.5, {"close": truth["close"]}) for i in range(6)])
        bear = Argument("r", "bear", [Claim("crit", "level right at entry", 0.9, {"close": truth["close"]})])
        v = E.judge(1, facts, cand, bull, bear, truth, {}, final_round=True)
        assert v.decision == REJECTED and "critical" in " ".join(v.rationale).lower()
        return


def test_claims_without_evidence_are_discounted_not_trusted(edge_universe):
    E = A.TechnicalEngine()
    arg = Argument("b", "bull", [Claim("c1", "trust me", 1.0, {})])
    E.verify(arg, {"close": 1.0})
    assert arg.claims[0].status == "unverifiable" and E.strength(arg) == pytest.approx(0.4)


def test_insufficient_history_asks_for_more_evidence():
    df = generate_universe(days=2, seed=1)["TCS"]
    cand = {"side": "LONG", "entry": 100.0, "stop": 99.0, "target": 102.0, "rr": 2.0, "risk": 1.0, "atr": 0.7}
    for E in (A.TechnicalEngine(), A.QuantEngine()):
        rec = E.run("TCS", df, {"candidate": cand})
        assert rec["verdict"]["decision"] == NEED_MORE


# ------------------------------------------------------------------ fundamentals
def test_placeholder_fundamentals_abstain(edge_universe):
    sym = "RELIANCE"
    df = edge_universe[sym].iloc[:800].reset_index(drop=True)
    cand = A.make_candidate(df) or {"side": "LONG", "entry": 100.0, "stop": 99.0, "target": 102.0, "rr": 2.0, "risk": 1.0, "atr": 1.0}
    rec = A.FundamentalEngine().run(sym, df, {"candidate": cand, "fundamentals": FundamentalsStore.placeholder()[sym]})
    assert rec["abstain"] and not rec["reliable"]
    assert "ABSTAIN" in rec["verdict"]["rationale"][0]


def good_fund(**kw):
    base = {"source": "screener.in export", "revenue_growth_yoy": 18.0, "profit_growth_yoy": 22.0, "roe": 21.0, "roce": 24.0,
            "debt_to_equity": 0.2, "pe": 20.0, "sector_pe": 26.0, "operating_cash_flow_positive": True,
            "promoter_holding_change_qoq": 0.4, "events": []}
    return {**base, **kw}


def test_strong_real_fundamentals_support_long_and_weak_ones_do_not():
    df = generate_universe(days=2, seed=1)["TCS"]
    cand = {"side": "LONG", "entry": 100.0, "stop": 99.0, "target": 102.0, "rr": 2.0, "risk": 1.0, "atr": 1.0}
    good = A.FundamentalEngine().run("TCS", df, {"candidate": cand, "fundamentals": good_fund()})
    assert not good["abstain"] and good["verdict"]["decision"] == APPROVED
    weak = A.FundamentalEngine().run("TCS", df, {"candidate": cand, "fundamentals": good_fund(
        revenue_growth_yoy=-5, profit_growth_yoy=-12, roe=5, roce=6, debt_to_equity=2.4, pe=45, sector_pe=25,
        operating_cash_flow_positive=False, promoter_holding_change_qoq=-1.5)})
    assert weak["verdict"]["decision"] == REJECTED


def test_earnings_tomorrow_blocks_a_trade():
    df = generate_universe(days=2, seed=1)["TCS"]
    cand = {"side": "LONG", "entry": 100.0, "stop": 99.0, "target": 102.0, "rr": 2.0, "risk": 1.0, "atr": 1.0}
    today = dt.date(2026, 11, 9)
    f = good_fund(events=[{"type": "earnings", "date": "2026-11-10"}])
    rec = A.FundamentalEngine().run("TCS", df, {"candidate": cand, "fundamentals": f, "today": today})
    assert rec["verdict"]["decision"] == REJECTED
    assert any("event" in r.lower() or "earnings" in r.lower() for r in rec["verdict"]["rationale"])


# ------------------------------------------------------------------ quant
def test_quant_finds_no_edge_in_a_random_walk(flat_universe):
    approved = total = 0
    for sym in ("RELIANCE", "TCS", "SBIN"):
        for end, df in slices(flat_universe[sym], 47):
            cand = A.make_candidate(df)
            if cand:
                total += 1
                approved += A.QuantEngine().run(sym, df, {"candidate": cand, "size": 100})["verdict"]["decision"] == APPROVED
    assert total > 20 and approved / total < 0.05


def test_quant_approves_when_a_real_edge_exists(edge_universe):
    approved = total = 0
    for sym in ("RELIANCE", "TCS", "SBIN"):
        for end, df in slices(edge_universe[sym], 47):
            cand = A.make_candidate(df)
            if cand:
                total += 1
                approved += A.QuantEngine().run(sym, df, {"candidate": cand, "size": 100})["verdict"]["decision"] == APPROVED
    assert approved / total > 0.10


def test_monte_carlo_matches_theory_for_a_driftless_walk():
    rng = np.random.default_rng(0)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.001, 600)))
    cand = {"side": "LONG", "entry": 100.0, "stop": 99.0, "target": 102.0, "rr": 2.0, "risk": 1.0}
    mc = A.QuantEngine.monte_carlo(c, cand, horizon=2500, n=3000, seed=5)   # long enough for the barriers to resolve
    assert mc["p_target"] == pytest.approx(1 / 3, abs=0.04)      # gambler's ruin 1/(1+RR)
    short = A.QuantEngine.monte_carlo(c, cand, horizon=100, n=3000, seed=5)
    assert short["p_target"] < mc["p_target"] and short["p_flat"] > 0.5      # a short horizon leaves most paths unresolved


def test_costs_in_r_are_charged():
    cand = {"side": "LONG", "entry": 1000.0, "stop": 995.0, "target": 1010.0, "rr": 2.0, "risk": 5.0}
    assert 0.1 < A.QuantEngine.cost_R(cand) < 1.0


# ------------------------------------------------------------------ master / boss judge
def test_boss_judge_approves_and_plan_is_consistent(edge_universe):
    a, df, b, o, *_ = find_approval(edge_universe)
    p = a["plan"]
    assert a["master"]["verdict"]["decision"] == APPROVED and p["qty"] >= 1
    assert (p["stop"] < p["entry"] < p["target"]) if a["decision"] == BUY else (p["stop"] > p["entry"] > p["target"])
    gates = {g["name"]: g["ok"] for g in a["master"]["verdict"]["gates"]}
    assert all(gates.values()) and {"market_open", "risk_limits", "min_rr"} <= set(gates)


def test_market_closed_means_wait_not_trade(edge_universe):
    a, df, b, o, fund, idx = find_approval(edge_universe)
    sym = a["symbol"]
    closed = Orchestrator().analyze(sym, df, fundamentals=fund.get(sym), broker=b, market_live=False, data_fresh=True, index_df=idx)
    assert closed["decision"] == WAIT and closed["plan"] is None


def test_stale_data_means_wait(edge_universe):
    a, df, b, o, fund, idx = find_approval(edge_universe)
    s = Orchestrator().analyze(a["symbol"], df, fundamentals=fund.get(a["symbol"]), broker=b, market_live=True, data_fresh=False, index_df=idx)
    assert s["decision"] == WAIT


def test_unknown_market_status_requests_more_evidence(edge_universe):
    a, df, b, o, fund, idx = find_approval(edge_universe)
    u = Orchestrator().analyze(a["symbol"], df, fundamentals=fund.get(a["symbol"]), broker=b, market_live=None, data_fresh=None, index_df=idx)
    assert u["decision"] == MORE and u["plan"] is None


def test_existing_position_blocks_a_second_decision(edge_universe):
    a, df, b, o, fund, idx = find_approval(edge_universe)
    first, why = o.execute(a, b)
    assert first is not None and why == "executed"
    again = o.analyze(a["symbol"], df, fundamentals=fund.get(a["symbol"]), broker=b, market_live=True, data_fresh=True, index_df=idx)
    assert again["decision"] == REJECT and not again["plan"]
    dup, why2 = o.execute(a, b)                         # replaying the old approval must not double-up
    assert dup is None


def test_trade_records_the_analysis_and_judge_decision(edge_universe):
    a, df, b, o, *_ = find_approval(edge_universe)
    order, _ = o.execute(a, b)
    pos = b.positions[a["symbol"]]
    assert pos.meta["analysis_id"] == a["id"] and pos.meta["decision"] == a["decision"]
    assert pos.meta["bull_claims"] and pos.meta["bear_claims"] is not None and "features" in pos.meta
    b.close_position(a["symbol"])
    t = b.trades[-1]
    assert t["meta"]["master_verdict"] == APPROVED and t["meta"]["verdicts"]["technical"] == APPROVED


def test_risk_limits_are_a_hard_gate(edge_universe):
    a, df, b, o, fund, idx = find_approval(edge_universe)
    b.halted, b.halt_reason = True, "test"
    h = Orchestrator().analyze(a["symbol"], df, fundamentals=fund.get(a["symbol"]), broker=b, market_live=True, data_fresh=True, index_df=idx)
    assert h["decision"] == REJECT and not h["plan"]


def test_analysis_is_json_serialisable(edge_universe):
    import json
    a, *_ = find_approval(edge_universe)
    json.dumps(a, default=str)
    json.dumps(compact(a))


def test_no_candidate_is_a_clean_reject():
    df = generate_universe(days=2, seed=1)["TCS"]
    a = Orchestrator().analyze("TCS", df, broker=None)
    assert a["decision"] == REJECT and a["candidate"] is None and "history" in a["summary"].lower()
