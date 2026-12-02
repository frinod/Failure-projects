"""
app/api/learning.py
====================
Self-learning dashboard API routes.
"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/learning", tags=["learning"])


@router.get("/stats")
async def learning_stats():
    """Performance statistics for the self-learning dashboard."""
    from app.learning.performance_tracker import compute_stats
    return compute_stats().to_dict()


@router.get("/trades")
async def learning_trades(limit: int = 50):
    """Full trade journal (most recent first)."""
    from app.learning.trade_journal import get_journal
    trades = sorted(get_journal().all(), key=lambda r: r.entry_time, reverse=True)
    return {"trades": [t.to_dict() for t in trades[:limit]], "total": len(trades)}


@router.get("/trades/{trade_id}")
async def learning_trade(trade_id: str):
    """Single trade record with failure analysis."""
    from app.learning.trade_journal import get_journal
    rec = get_journal().get(trade_id)
    if rec is None:
        return {"error": "not_found"}
    return rec.to_dict()


@router.post("/trades/{trade_id}/analyse")
async def analyse_trade(trade_id: str):
    """Run failure analysis on a losing trade and persist the results."""
    from app.learning.failure_analyser import analyse_failure
    from app.learning.trade_journal import get_journal
    journal = get_journal()
    rec = journal.get(trade_id)
    if rec is None:
        return {"error": "not_found"}
    if rec.outcome != "loss":
        return {"error": "only_losses_analysed", "outcome": rec.outcome}
    reasons, suggestions = analyse_failure(rec)
    rec.failure_reasons = reasons
    rec.improvement_suggestions = suggestions
    rec.failure_analysed = True
    journal.update(rec)
    return {"trade_id": trade_id, "failure_reasons": reasons,
            "improvement_suggestions": suggestions}


@router.post("/analyse-all-losses")
async def analyse_all_losses():
    """Run failure analysis on all unanalysed losing trades."""
    from app.learning.failure_analyser import analyse_failure
    from app.learning.trade_journal import get_journal
    journal = get_journal()
    analysed = 0
    for rec in journal.losses():
        if not rec.failure_analysed:
            reasons, suggestions = analyse_failure(rec)
            rec.failure_reasons = reasons
            rec.improvement_suggestions = suggestions
            rec.failure_analysed = True
            journal.update(rec)
            analysed += 1
    return {"analysed": analysed}


class RecordEntryRequest(BaseModel):
    symbol: str
    side: str
    quantity: int
    entry_price: float
    stop_price: float
    target_price: float
    ta_signal: str = ""
    ta_score: float = 0.0
    mc_prob_up: float = 50.0
    fundamental_bias: str = "NEUTRAL"
    news_bias: str = "NEUTRAL"
    debate_verdict: str = "abstain"
    bull_confidence: float = 0.0
    bear_confidence: float = 0.0
    net_edge: float = 0.0
    reward_risk: float = 0.0


@router.post("/record-entry")
async def record_entry(req: RecordEntryRequest):
    """Record a new trade entry in the journal."""
    from app.learning.trade_journal import get_journal
    rec = get_journal().record_entry(
        symbol=req.symbol, side=req.side, quantity=req.quantity,
        entry_price=req.entry_price, stop=req.stop_price, target=req.target_price,
        context={
            "ta_signal": req.ta_signal, "ta_score": req.ta_score,
            "mc_prob_up": req.mc_prob_up, "fundamental_bias": req.fundamental_bias,
            "news_bias": req.news_bias, "debate_verdict": req.debate_verdict,
            "bull_confidence": req.bull_confidence, "bear_confidence": req.bear_confidence,
            "net_edge": req.net_edge, "reward_risk": req.reward_risk,
        }
    )
    return rec.to_dict()


class RecordExitRequest(BaseModel):
    trade_id: str
    exit_price: float
    pnl: float


@router.post("/record-exit")
async def record_exit(req: RecordExitRequest):
    """Record a trade exit and trigger failure analysis if it's a loss."""
    from app.learning.failure_analyser import analyse_failure
    from app.learning.trade_journal import get_journal
    journal = get_journal()
    rec = journal.record_exit(req.trade_id, req.exit_price, req.pnl)
    if rec is None:
        return {"error": "not_found"}
    if rec.outcome == "loss":
        reasons, suggestions = analyse_failure(rec)
        rec.failure_reasons = reasons
        rec.improvement_suggestions = suggestions
        rec.failure_analysed = True
        journal.update(rec)
    return rec.to_dict()
