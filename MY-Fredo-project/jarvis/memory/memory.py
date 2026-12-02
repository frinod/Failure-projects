from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Optional

from jarvis.memory.working import ConversationTurn, WorkingMemory
from jarvis.memory.episodic import Episode, EpisodicMemory
from jarvis.memory.preferences import UserPreferences


@dataclass
class MemoryContext:
    """Compact context block injected into the system prompt."""
    user_name: Optional[str]
    preferences_summary: str
    recent_episodes: list[str]   # short summaries

    def to_prompt_block(self) -> str:
        lines = ["[MEMORY CONTEXT]"]
        if self.user_name:
            lines.append(f"User name: {self.user_name}")
        if self.preferences_summary:
            lines.append(f"Preferences: {self.preferences_summary}")
        if self.recent_episodes:
            lines.append("Recent context:")
            for ep in self.recent_episodes[:3]:
                lines.append(f"  - {ep}")
        return "\n".join(lines)


class Memory:
    def __init__(
        self,
        working: WorkingMemory,
        episodic: EpisodicMemory,
        preferences: UserPreferences,
        session_id: str,
    ) -> None:
        self._working = working
        self._episodic = episodic
        self._preferences = preferences
        self._session_id = session_id

    @property
    def working(self) -> WorkingMemory:
        return self._working

    @property
    def preferences(self) -> UserPreferences:
        return self._preferences

    async def record_turn(self, user_text: str, assistant_text: str) -> None:
        """Record a completed conversation turn to working + episodic memory."""
        self._working.push_turn(ConversationTurn(role="user", content=user_text))
        self._working.push_turn(ConversationTurn(role="assistant", content=assistant_text))

        # Build a compact summary for episodic storage
        summary = f"User: {user_text[:120]} | JARVIS: {assistant_text[:120]}"
        await self._episodic.record(Episode(
            session_id=self._session_id,
            summary=summary,
            type="conversation",
        ))

    async def build_context(self, query: str) -> MemoryContext:
        """Build memory context to inject into the system prompt."""
        user_name = await self._preferences.get("jarvis.name")

        # Summarise preferences
        prefs = await self._preferences.list()
        pref_parts = []
        for k, v in prefs.items():
            if k != "jarvis.name":
                pref_parts.append(f"{k.split('.')[-1]}={v}")
        preferences_summary = ", ".join(pref_parts[:5]) if pref_parts else ""

        # Recent episodes from this session
        recent = await self._episodic.recall_by_session(self._session_id, limit=5)
        episode_summaries = [ep.summary for ep in recent]

        return MemoryContext(
            user_name=user_name,
            preferences_summary=preferences_summary,
            recent_episodes=episode_summaries,
        )

    async def search_episodes(self, query: str, limit: int = 5) -> list[Episode]:
        return await self._episodic.search(query, limit)

    async def clear_session(self) -> None:
        self._working.clear()


def build_memory(db_path: str) -> Memory:
    session_id = str(uuid.uuid4())
    return Memory(
        working=WorkingMemory(max_turns=50),
        episodic=EpisodicMemory(db_path),
        preferences=UserPreferences(db_path),
        session_id=session_id,
    )
