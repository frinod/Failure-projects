"""
Tests for Phase 1 market-status detection and the Phase 2 state-machine glue.
Clock tests inject fixed datetimes (no real-time dependence). Controller tests
use a fake clock + fake Time Machine so no network/backtest runs.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.market.clock import MarketClock, MarketState, set_holiday_provider
from app.market.controller import StateController
from app.market.optimizer import OptimizedParams, load_params, save_params

IST = ZoneInfo("Asia/Kolkata")


# ── Clock ──────────────────────────────────────────────────────────────────

def _clock():
    # Deterministic holiday provider: only Jan 26 2026 is a holiday here.
    set_holiday_provider(lambda d: d.isoformat() == "2026-01-26")
    return MarketClock()


def test_open_during_session_weekday():
    st = _clock().status(at=datetime(2026, 11, 10, 10, 0, tzinfo=IST))  # Tue
    assert st.state is MarketState.OPEN
    assert st.is_tradeable


def test_pre_open_window():
    st = _clock().status(at=datetime(2026, 11, 10, 9, 5, tzinfo=IST))
    assert st.state is MarketState.PRE_OPEN
    assert not st.is_tradeable


def test_closed_after_session():
    st = _clock().status(at=datetime(2026, 11, 10, 16, 0, tzinfo=IST))
    assert st.state is MarketState.CLOSED
    assert not st.is_tradeable


def test_closed_before_preopen():
    st = _clock().status(at=datetime(2026, 11, 10, 7, 0, tzinfo=IST))
    assert st.state is MarketState.CLOSED


def test_weekend():
    st = _clock().status(at=datetime(2026, 11, 7, 10, 0, tzinfo=IST))  # Sat
    assert st.state is MarketState.WEEKEND


def test_holiday_precedence_over_weekday():
    st = _clock().status(at=datetime(2026, 1, 26, 10, 0, tzinfo=IST))  # Mon holiday
    assert st.state is MarketState.HOLIDAY


def test_next_open_skips_weekend():
    # Friday after close -> next open should be Monday.
    st = _clock().status(at=datetime(2026, 11, 6, 16, 0, tzinfo=IST))  # Fri
    assert st.next_open_ist is not None
    nd = datetime.fromisoformat(st.next_open_ist)
    assert nd.weekday() == 0  # Monday
    assert st.seconds_to_next_open > 0


def test_next_open_same_day_before_open():
    st = _clock().status(at=datetime(2026, 11, 10, 8, 0, tzinfo=IST))  # Tue pre
    nd = datetime.fromisoformat(st.next_open_ist)
    assert nd.date() == datetime(2026, 11, 10).date()


# ── Optimizer persistence ───────────────────────────────────────────────────

def test_params_save_and_load(tmp_path, monkeypatch):
    import app.market.optimizer as opt
    monkeypatch.setattr(opt, "_PARAMS_PATH", tmp_path / "p.json")
    p = OptimizedParams(min_score=0.4, max_hold_bars=30, atr_stop=1.5,
                        atr_target=3.0, mean_return_pct=1.2, note="test")
    opt.save_params(p)
    loaded = opt.load_params()
    assert loaded.min_score == 0.4
    assert loaded.max_hold_bars == 30
    assert loaded.note == "test"


def test_load_params_defaults_when_missing(tmp_path, monkeypatch):
    import app.market.optimizer as opt
    monkeypatch.setattr(opt, "_PARAMS_PATH", tmp_path / "missing.json")
    p = opt.load_params()
    assert "defaults" in p.note


# ── Controller mode switching (fake clock + fake time machine) ──────────────

class _FakeClock:
    def __init__(self, state):
        self._state = state
    def status(self, at=None):
        from app.market.clock import MarketStatus
        return MarketStatus(state=self._state, now_ist="2026-11-07T10:00:00+05:30",
                            is_tradeable=self._state is MarketState.OPEN,
                            session_open="09:15", session_close="15:30")


class _FakeTimeMachine:
    def __init__(self):
        self.calls = 0
    async def optimize(self, **kwargs):
        self.calls += 1
        return OptimizedParams(optimised_at=123.0, note="fake")


async def test_controller_closed_runs_time_machine_once():
    tm = _FakeTimeMachine()
    ctrl = StateController(clock=_FakeClock(MarketState.WEEKEND), time_machine=tm)
    await ctrl.step()
    await ctrl.step()   # second step in same close must NOT re-run
    assert tm.calls == 1
    assert ctrl.status.mode == "time_machine"


async def test_controller_preopen_is_idle():
    ctrl = StateController(clock=_FakeClock(MarketState.PRE_OPEN),
                           time_machine=_FakeTimeMachine())
    await ctrl.step()
    assert ctrl.status.mode == "idle"


async def test_controller_holiday_runs_time_machine():
    tm = _FakeTimeMachine()
    ctrl = StateController(clock=_FakeClock(MarketState.HOLIDAY), time_machine=tm)
    await ctrl.step()
    assert tm.calls == 1
    assert ctrl.status.mode == "time_machine"
