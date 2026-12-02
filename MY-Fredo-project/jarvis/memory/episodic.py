from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

import aiosqlite


@dataclass
class Episode:
    session_id: str
    summary: str
    type: str = "conversation"
    content: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: Optional[datetime] = None


class EpisodicMemory:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    async def record(self, episode: Episode) -> None:
        async with aiosqlite.connect(self._db_path) as db:
            await db.execute(
                """INSERT INTO episodes (id, session_id, type, summary, content, metadata)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    episode.id,
                    episode.session_id,
                    episode.type,
                    episode.summary,
                    episode.content,
                    json.dumps(episode.metadata),
                ),
            )
            await db.commit()

    async def recall_recent(self, limit: int = 10) -> list[Episode]:
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM episodes ORDER BY timestamp DESC LIMIT ?", (limit,)
            ) as cur:
                rows = await cur.fetchall()
        return [_row_to_episode(r) for r in rows]

    async def search(self, query: str, limit: int = 5) -> list[Episode]:
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT e.* FROM episodes e
                   JOIN episodes_fts f ON e.rowid = f.rowid
                   WHERE episodes_fts MATCH ?
                   ORDER BY rank LIMIT ?""",
                (query, limit),
            ) as cur:
                rows = await cur.fetchall()
        return [_row_to_episode(r) for r in rows]

    async def recall_by_session(self, session_id: str, limit: int = 20) -> list[Episode]:
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM episodes WHERE session_id = ? ORDER BY timestamp DESC LIMIT ?",
                (session_id, limit),
            ) as cur:
                rows = await cur.fetchall()
        return [_row_to_episode(r) for r in rows]


def _row_to_episode(row: aiosqlite.Row) -> Episode:
    return Episode(
        id=row["id"],
        session_id=row["session_id"],
        type=row["type"],
        summary=row["summary"],
        content=row["content"],
        metadata=json.loads(row["metadata"] or "{}"),
        timestamp=datetime.fromisoformat(row["timestamp"]) if row["timestamp"] else None,
    )
