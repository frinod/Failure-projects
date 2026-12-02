from __future__ import annotations

import os
import tempfile
import pytest

from jarvis.memory.working import WorkingMemory, ConversationTurn
from jarvis.memory.episodic import EpisodicMemory, Episode
from jarvis.memory.preferences import UserPreferences
from jarvis.memory.db import init_db


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "test.db")
    return path


@pytest.fixture(autouse=True)
async def setup_db(db_path):
    await init_db(db_path)


# ------------------------------------------------------------------
# WorkingMemory
# ------------------------------------------------------------------

def test_working_memory_push_and_get():
    wm = WorkingMemory(max_turns=10)
    wm.push_turn(ConversationTurn(role="user", content="hello"))
    wm.push_turn(ConversationTurn(role="assistant", content="hi"))
    turns = wm.get_turns()
    assert len(turns) == 2
    assert turns[0].role == "user"
    assert turns[1].role == "assistant"


def test_working_memory_max_turns():
    wm = WorkingMemory(max_turns=4)
    for i in range(6):
        wm.push_turn(ConversationTurn(role="user", content=f"msg {i}"))
    assert len(wm.get_turns()) == 4


def test_working_memory_kv():
    wm = WorkingMemory()
    wm.set("key", "value")
    assert wm.get("key") == "value"
    wm.delete("key")
    assert wm.get("key") is None


def test_working_memory_clear():
    wm = WorkingMemory()
    wm.push_turn(ConversationTurn(role="user", content="hello"))
    wm.set("x", 1)
    wm.clear()
    assert wm.get_turns() == []
    assert wm.get("x") is None


# ------------------------------------------------------------------
# EpisodicMemory
# ------------------------------------------------------------------

@pytest.mark.asyncio
async def test_episodic_record_and_recall(db_path):
    em = EpisodicMemory(db_path)
    ep = Episode(session_id="s1", summary="User asked about weather")
    await em.record(ep)
    recent = await em.recall_recent(limit=5)
    assert len(recent) == 1
    assert recent[0].summary == "User asked about weather"


@pytest.mark.asyncio
async def test_episodic_recall_by_session(db_path):
    em = EpisodicMemory(db_path)
    await em.record(Episode(session_id="s1", summary="session 1 turn"))
    await em.record(Episode(session_id="s2", summary="session 2 turn"))
    s1 = await em.recall_by_session("s1")
    assert len(s1) == 1
    assert s1[0].session_id == "s1"


@pytest.mark.asyncio
async def test_episodic_fts_search(db_path):
    em = EpisodicMemory(db_path)
    await em.record(Episode(session_id="s1", summary="User asked about Python programming"))
    await em.record(Episode(session_id="s1", summary="User asked about the weather today"))
    results = await em.search("Python", limit=5)
    assert len(results) == 1
    assert "Python" in results[0].summary


# ------------------------------------------------------------------
# UserPreferences
# ------------------------------------------------------------------

@pytest.mark.asyncio
async def test_preferences_set_and_get(db_path):
    prefs = UserPreferences(db_path)
    await prefs.set("jarvis.name", "Eduardo")
    val = await prefs.get("jarvis.name")
    assert val == "Eduardo"


@pytest.mark.asyncio
async def test_preferences_default(db_path):
    prefs = UserPreferences(db_path)
    val = await prefs.get("nonexistent", default="fallback")
    assert val == "fallback"


@pytest.mark.asyncio
async def test_preferences_update(db_path):
    prefs = UserPreferences(db_path)
    await prefs.set("jarvis.name", "Eduardo")
    await prefs.set("jarvis.name", "Fredo")
    val = await prefs.get("jarvis.name")
    assert val == "Fredo"


@pytest.mark.asyncio
async def test_preferences_delete(db_path):
    prefs = UserPreferences(db_path)
    await prefs.set("jarvis.name", "Eduardo")
    await prefs.delete("jarvis.name")
    val = await prefs.get("jarvis.name")
    assert val is None


@pytest.mark.asyncio
async def test_preferences_list(db_path):
    prefs = UserPreferences(db_path)
    await prefs.set("jarvis.name", "Eduardo")
    await prefs.set("jarvis.timezone", "UTC+1")
    all_prefs = await prefs.list()
    assert "jarvis.name" in all_prefs
    assert "jarvis.timezone" in all_prefs
