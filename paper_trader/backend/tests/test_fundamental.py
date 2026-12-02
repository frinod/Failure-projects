"""
Tests for the fundamental analysis engine. The scorer is a pure function, so
these use mocked yfinance-style info dicts -- no network.
"""
import pytest

from app.analysis.fundamental.engine import score_fundamentals


def test_strong_company_is_bullish():
    info = {"trailingPE": 12, "priceToBook": 2.0, "returnOnEquity": 0.22,
            "profitMargins": 0.18, "debtToEquity": 30, "earningsGrowth": 0.15}
    r = score_fundamentals(info, "GOOD")
    assert r.ok
    assert r.bias == "BULLISH"
    assert r.score > 0.25
    assert r.roe == 0.22


def test_weak_company_is_bearish():
    info = {"trailingPE": 60, "priceToBook": 12, "returnOnEquity": 0.02,
            "profitMargins": -0.05, "debtToEquity": 250, "earningsGrowth": -0.2}
    r = score_fundamentals(info, "BAD")
    assert r.bias == "BEARISH"
    assert r.score < -0.25


def test_no_data_is_error():
    r = score_fundamentals({}, "EMPTY")
    assert not r.ok
    assert r.error == "no_fundamental_data"


def test_partial_data_still_scores():
    # Only ROE present -> should still produce a result.
    r = score_fundamentals({"returnOnEquity": 0.20}, "PARTIAL")
    assert r.ok
    assert r.roe == 0.20


def test_debt_to_equity_percent_normalised():
    # yfinance often reports D/E as a percentage-like number (e.g. 40 == 0.4).
    info = {"returnOnEquity": 0.16, "debtToEquity": 40}
    r = score_fundamentals(info, "X")
    assert any("Low leverage" in s for s in r.signals)


def test_output_has_disclaimer():
    r = score_fundamentals({"returnOnEquity": 0.2}, "X")
    assert "not a price prediction" in r.to_dict()["disclaimer"].lower()
