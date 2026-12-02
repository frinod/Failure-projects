"""
app/news/engine.py
==================
NewsEngine -- aggregates headlines and scores sentiment into a NewsResult the
debate/screening agents can cite as a (weak) evidence source.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.news.sentiment import aggregate, score_headline
from app.news.sources import fetch_rss


@dataclass
class NewsResult:
    symbol: str
    bias: str = "NEUTRAL"             # BULLISH / BEARISH / NEUTRAL
    sentiment_score: float = 0.0      # -1..+1 mean headline sentiment
    confidence: float = 0.0           # 0..0.8 (capped -- weak source)
    headline_count: int = 0
    scored_count: int = 0             # headlines that carried sentiment words
    regulatory_count: int = 0         # official NSE/BSE/SEBI announcements included
    top_headlines: List[Dict[str, Any]] = field(default_factory=list)
    fetched_at: float = 0.0
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol, "bias": self.bias,
            "sentiment_score": round(self.sentiment_score, 4),
            "confidence": round(self.confidence, 4),
            "headline_count": self.headline_count, "scored_count": self.scored_count,
            "regulatory_count": self.regulatory_count,
            "top_headlines": self.top_headlines, "fetched_at": self.fetched_at,
            "error": self.error,
            "disclaimer": "Free news sentiment is a weak, noisy signal from a "
                          "keyword scorer -- NOT a price prediction. Regulatory "
                          "items are weighted higher but still not predictive.",
        }


class NewsEngine:
    """Fetches headlines and scores sentiment. Never raises."""

    def __init__(self, ttl_s: float = 300.0, include_regulatory: bool = True) -> None:
        self._ttl_s = ttl_s
        self._include_regulatory = include_regulatory
        self._cache: Dict[str, NewsResult] = {}

    async def analyse(self, symbol: str, limit: int = 15) -> NewsResult:
        key = symbol.upper()
        cached = self._cache.get(key)
        if cached and (time.time() - cached.fetched_at) < self._ttl_s:
            return cached
        try:
            feed = await asyncio.to_thread(fetch_rss, symbol, limit)
        except Exception as exc:  # noqa: BLE001
            return NewsResult(symbol=symbol, error=str(exc), fetched_at=time.time())

        general_items = list(feed.items) if feed.ok else []

        # Regulatory / exchange announcements (official, higher weight).
        regulatory_items = []
        if self._include_regulatory:
            try:
                from app.news.regulatory import fetch_regulatory
                reg = await asyncio.to_thread(fetch_regulatory, symbol, 10)
                if reg.ok:
                    regulatory_items = reg.items
            except Exception:
                regulatory_items = []

        all_items = regulatory_items + general_items
        if not all_items:
            return NewsResult(symbol=symbol, error=feed.error or "no_news",
                              fetched_at=time.time())

        # Score: regulatory headlines get a 1.5x weight in aggregation by
        # duplicating their contribution (simple, transparent up-weighting).
        reg_scores = [score_headline(it.title) for it in regulatory_items]
        gen_scores = [score_headline(it.title) for it in general_items]
        weighted = reg_scores + reg_scores[: len(reg_scores) // 2] + gen_scores
        mean, bias, confidence = aggregate(weighted if weighted else gen_scores)

        ranked = sorted(
            [(it, s) for it, s in
             list(zip(regulatory_items, reg_scores)) + list(zip(general_items, gen_scores))
             if s.matched],
            key=lambda pair: abs(pair[1].score), reverse=True)[:5]
        top = [{"title": it.title, "score": s.score, "matched": s.matched,
                "source": it.source, "link": it.link} for it, s in ranked]

        result = NewsResult(
            symbol=symbol, bias=bias, sentiment_score=mean, confidence=confidence,
            headline_count=len(all_items),
            scored_count=sum(1 for s in (reg_scores + gen_scores) if s.matched),
            regulatory_count=len(regulatory_items),
            top_headlines=top, fetched_at=time.time())
        self._cache[key] = result
        return result


_engine: Optional[NewsEngine] = None


def get_news_engine() -> NewsEngine:
    global _engine
    if _engine is None:
        _engine = NewsEngine()
    return _engine
