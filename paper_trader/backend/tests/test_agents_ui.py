"""
Tests for the named-bot agent registry + hire mechanism + activity tracking.
No network.
"""
import pytest

from app.agents import activity
from app.agents.registry_status import get_agent_status, hire, reset_hired


@pytest.fixture(autouse=True)
def _reset():
    reset_hired()
    activity.get_activity().clear()
    yield
    reset_hired()
    activity.get_activity().clear()


def test_roster_has_all_named_bots():
    snap = get_agent_status()
    names = {b["name"] for b in snap["bots"]}
    assert names == {"ChartBot", "CandleBot", "QuantBot", "NewsBot",
                     "BullBot", "BearBot", "JudgeBot"}


def test_departments_grouping():
    snap = get_agent_status()
    assert "Technical Analysis" in snap["departments"]
    assert "Adjudication" in snap["departments"]
    # ChartBot and CandleBot are both in Technical Analysis.
    ta = {b["name"] for b in snap["departments"]["Technical Analysis"]}
    assert {"ChartBot", "CandleBot"} <= ta


def test_data_flow_edges_point_to_judge():
    snap = get_agent_status()
    edges = snap["data_flow"]
    # BullBot and BearBot feed JudgeBot.
    to_judge = {e["from"] for e in edges if e["to"] == "JudgeBot"}
    assert to_judge == {"BullBot", "BearBot"}


def test_activity_reflected_in_status():
    activity.record("technical", "analyzing")
    snap = get_agent_status()
    chart = next(b for b in snap["bots"] if b["name"] == "ChartBot")
    assert chart["status"] == "analyzing"


def test_idle_default():
    snap = get_agent_status()
    judge = next(b for b in snap["bots"] if b["name"] == "JudgeBot")
    assert judge["status"] == "idle"


def test_hire_increments_instances():
    r = hire("CandleBot")
    assert r["ok"] is True
    assert r["instances"] == 2
    # CandleBot is a scan bot -> hiring adds a REAL worker to the pool.
    assert r["real_scaling"] is True
    assert "real worker" in r["note"].lower()
    snap = get_agent_status()
    candle = next(b for b in snap["bots"] if b["name"] == "CandleBot")
    assert candle["instances"] == 2


def test_hire_unknown_bot_rejected():
    r = hire("GhostBot")
    assert r["ok"] is False
    assert "unknown" in r["error"].lower()


def test_hire_multiple_times():
    hire("QuantBot"); hire("QuantBot")
    snap = get_agent_status()
    quant = next(b for b in snap["bots"] if b["name"] == "QuantBot")
    assert quant["instances"] == 3
    assert snap["total_instances"] == 7 + 2  # 7 base + 2 extra
