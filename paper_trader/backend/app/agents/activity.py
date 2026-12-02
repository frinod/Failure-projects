"""
app/agents/activity.py
======================
Lightweight in-memory activity recorder. The real pipeline (build_bundle) and
the debate agents call record() as they work, so the Org/Workspace UI shows
GENUINE per-bot status instead of mock animations.

Keys: technical, quant, news, bull, bear, judge.
Statuses: analyzing, debating, auditing, idle.
Thread-safe-enough for this single-process app (dict writes are atomic in
CPython); never raises.
"""
from __future__ import annotations

import time
from typing import Dict


class ActivityTracker:
    def __init__(self) -> None:
        self._state: Dict[str, Dict] = {}

    def record(self, key: str, status: str) -> None:
        try:
            self._state[key] = {"status": status, "ts": time.time()}
        except Exception:
            pass

    def get(self, key: str):
        return self._state.get(key)

    def snapshot(self) -> Dict[str, Dict]:
        return dict(self._state)

    def clear(self) -> None:
        self._state.clear()


_tracker = ActivityTracker()


def get_activity() -> ActivityTracker:
    return _tracker


def record(key: str, status: str) -> None:
    _tracker.record(key, status)
