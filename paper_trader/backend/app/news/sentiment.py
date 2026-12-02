"""
app/news/sentiment.py
=====================
Transparent keyword/lexicon sentiment scorer for financial headlines.

Why keyword-based (not an ML model)?
  - Zero dependencies, deterministic, and AUDITABLE: every score traces to the
    exact words matched. The validation agents can re-check it.
  - Honest about its limits: it does not understand context, sarcasm, or
    negation well. It is a WEAK signal, flagged as such.
  - Pluggable: score_headline() can be swapped for a FinBERT-style model later
    behind the same interface without changing the engine or agents.

Lexicons below are finance-oriented and intentionally small and explicit.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

# Finance sentiment lexicons. Weighted; extend as needed.
_BULLISH = {
    "surge": 1.0, "jumps": 1.0, "rally": 1.0, "soars": 1.0, "gains": 0.7,
    "rises": 0.6, "beats": 0.9, "upgrade": 0.9, "outperform": 0.8, "profit": 0.6,
    "record": 0.7, "growth": 0.6, "bullish": 1.0, "buy": 0.6, "high": 0.4,
    "strong": 0.6, "wins": 0.7, "approval": 0.7, "expansion": 0.6, "dividend": 0.4,
}
_BEARISH = {
    "plunge": -1.0, "crash": -1.0, "falls": -0.6, "drops": -0.7, "slumps": -0.9,
    "misses": -0.9, "downgrade": -0.9, "underperform": -0.8, "loss": -0.8,
    "fraud": -1.0, "probe": -0.8, "lawsuit": -0.7, "bearish": -1.0, "sell": -0.6,
    "cut": -0.5, "weak": -0.6, "warning": -0.7, "default": -1.0, "ban": -0.8,
    "penalty": -0.8, "scam": -1.0, "resign": -0.6, "decline": -0.6, "slump": -0.9,
}
_NEGATORS = {"no", "not", "never", "without", "despite", "avoids", "denies"}

_WORD = re.compile(r"[a-zA-Z]+")


# ── Optional VADER blend ─────────────────────────────────────────────────────
# VADER (if installed) handles general sentiment, intensity, and negation well.
# We BLEND it with the finance lexicon, which knows domain terms VADER does not
# (e.g. "downgrade", "probe", "default"). If VADER is absent, we fall back to
# the lexicon alone -- score_headline's interface is unchanged either way.
_vader = None
_vader_tried = False


def _get_vader():
    global _vader, _vader_tried
    if not _vader_tried:
        _vader_tried = True
        try:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
            _vader = SentimentIntensityAnalyzer()
        except Exception:
            _vader = None
    return _vader


def sentiment_backend() -> str:
    """Report which scorer is active (for status/transparency)."""
    return "vader+lexicon" if _get_vader() is not None else "lexicon"


@dataclass
class HeadlineScore:
    title: str
    score: float                 # -1..+1
    matched: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"title": self.title, "score": round(self.score, 3), "matched": self.matched}


def _lexicon_score(title: str) -> HeadlineScore:
    """Finance keyword/lexicon scorer (the original, always available)."""
    words = [w.lower() for w in _WORD.findall(title)]
    total = 0.0
    hits: List[str] = []
    for i, w in enumerate(words):
        val = _BULLISH.get(w, 0.0) + _BEARISH.get(w, 0.0)
        if val == 0.0:
            continue
        neg = i > 0 and words[i - 1] in _NEGATORS
        if neg:
            val = -val
        total += val
        hits.append(f"{'!' if neg else ''}{w}({val:+.1f})")
    squashed = max(-1.0, min(1.0, total / 2.0))
    return HeadlineScore(title=title, score=round(squashed, 3), matched=hits)


def score_headline(title: str) -> HeadlineScore:
    """
    Score one headline. Blends VADER (if available) with the finance lexicon.

    - lexicon score captures domain terms and shows the matched words (audit).
    - VADER score captures general tone/negation/intensity.
    - Final = weighted blend; if VADER is absent, lexicon only.
    The `matched` list always comes from the lexicon so the result stays
    auditable (you can see which finance words fired).
    """
    lex = _lexicon_score(title)
    vader = _get_vader()
    if vader is None:
        return lex
    try:
        compound = vader.polarity_scores(title)["compound"]  # -1..+1
    except Exception:
        return lex
    # If the lexicon found domain terms, trust it more (0.6) than VADER (0.4);
    # if it found none, lean on VADER so we still catch general tone.
    if lex.matched:
        blended = 0.6 * lex.score + 0.4 * compound
        matched = lex.matched + [f"vader({compound:+.2f})"]
    else:
        blended = 0.5 * compound
        matched = [f"vader({compound:+.2f})"] if abs(compound) >= 0.25 else []
    return HeadlineScore(title=title, score=round(max(-1.0, min(1.0, blended)), 3),
                         matched=matched)


def aggregate(scores: List[HeadlineScore]) -> Tuple[float, str, float]:
    """
    Aggregate headline scores into (mean_score, bias, confidence).

    confidence reflects BOTH how many headlines carried sentiment and how
    one-sided they were -- a single headline, or a 50/50 split, yields low
    confidence. Honest: this is a weak signal by construction.
    """
    scored = [s for s in scores if s.matched]
    if not scored:
        return 0.0, "NEUTRAL", 0.0
    mean = sum(s.score for s in scored) / len(scored)
    # Agreement: fraction of scored headlines sharing the sign of the mean.
    if mean != 0:
        agree = sum(1 for s in scored if (s.score > 0) == (mean > 0)) / len(scored)
    else:
        agree = 0.5
    coverage = min(len(scored) / 8.0, 1.0)      # more headlines -> more signal
    confidence = round(min(abs(mean) * agree * coverage, 0.8), 3)  # capped: weak source
    if mean >= 0.15:
        bias = "BULLISH"
    elif mean <= -0.15:
        bias = "BEARISH"
    else:
        bias = "NEUTRAL"
    return round(mean, 3), bias, confidence
