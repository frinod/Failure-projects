"""
Tests for the news module: sentiment scoring (pure) and RSS parsing (mocked
XML, no network).
"""
import pytest

from app.news.sentiment import aggregate, score_headline


# ── Sentiment scoring ────────────────────────────────────────────────────────

def test_bullish_headline_scores_positive():
    s = score_headline("Reliance shares surge to record high on strong profit")
    assert s.score > 0
    assert s.matched


def test_bearish_headline_scores_negative():
    s = score_headline("Company shares plunge after fraud probe and downgrade")
    assert s.score < 0


def test_neutral_headline_scores_zero():
    s = score_headline("Company to hold annual general meeting next week")
    assert s.score == 0.0
    assert s.matched == []


def test_negation_flips_sentiment():
    pos = score_headline("Stock gains today").score
    neg = score_headline("Stock not gains today").score
    assert pos > 0 and neg < 0


def test_score_bounded():
    s = score_headline("surge rally jumps soars record profit beats upgrade strong wins")
    assert -1.0 <= s.score <= 1.0


def test_aggregate_bullish():
    scores = [score_headline(t) for t in [
        "Stock surges on record profit",
        "Shares rally after upgrade",
        "Company beats estimates, gains",
    ]]
    mean, bias, conf = aggregate(scores)
    assert bias == "BULLISH"
    assert mean > 0
    assert 0 < conf <= 0.8   # capped -- weak source


def test_aggregate_neutral_when_no_sentiment():
    scores = [score_headline("Company to hold meeting"),
              score_headline("Board appoints new director")]
    mean, bias, conf = aggregate(scores)
    assert bias == "NEUTRAL"
    assert conf == 0.0


def test_aggregate_mixed_lowers_confidence():
    scores = [score_headline("Stock surges on profit"),
              score_headline("Stock plunges on loss")]
    mean, bias, conf = aggregate(scores)
    # Opposing headlines -> low agreement -> low confidence.
    assert conf < 0.3


# ── RSS parsing (mocked XML) ─────────────────────────────────────────────────

_SAMPLE_RSS = b"""<?xml version="1.0"?>
<rss version="2.0"><channel>
  <item>
    <title>Reliance shares surge to record high</title>
    <link>https://example.com/a</link>
    <pubDate>Sat, 07 Nov 2026 09:00:00 GMT</pubDate>
    <source url="https://moneycontrol.com">MoneyControl</source>
  </item>
  <item>
    <title>Reliance announces Q3 results</title>
    <link>https://example.com/b</link>
    <pubDate>Sat, 07 Nov 2026 08:00:00 GMT</pubDate>
  </item>
</channel></rss>"""


def test_rss_parse(monkeypatch):
    import httpx

    from app.news import sources

    class _Resp:
        content = _SAMPLE_RSS
        def raise_for_status(self):
            pass

    monkeypatch.setattr(httpx, "get", lambda *a, **k: _Resp())
    feed = sources.fetch_rss("RELIANCE")
    assert feed.ok
    assert len(feed.items) == 2
    assert feed.items[0].title.startswith("Reliance shares surge")
    assert feed.items[0].source == "MoneyControl"


def test_rss_fetch_failure_is_graceful(monkeypatch):
    import httpx

    from app.news import sources

    def _boom(*a, **k):
        raise RuntimeError("network down")

    monkeypatch.setattr(httpx, "get", _boom)
    feed = sources.fetch_rss("RELIANCE")
    assert not feed.ok
    assert feed.items == []
