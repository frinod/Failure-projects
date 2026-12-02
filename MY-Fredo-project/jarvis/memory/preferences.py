from __future__ import annotations

import json
from typing import Any

import aiosqlite


class UserPreferences:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    async def set(self, key: str, value: Any, description: str = "") -> None:
        async with aiosqlite.connect(self._db_path) as db:
            await db.execute(
                """INSERT INTO preferences (key, value, updated_at, description)
                   VALUES (?, ?, datetime('now'), ?)
                   ON CONFLICT(key) DO UPDATE SET
                       value = excluded.value,
                       updated_at = excluded.updated_at,
                       description = excluded.description""",
                (key, json.dumps(value), description),
            )
            await db.commit()

    async def get(self, key: str, default: Any = None) -> Any:
        async with aiosqlite.connect(self._db_path) as db:
            async with db.execute(
                "SELECT value FROM preferences WHERE key = ?", (key,)
            ) as cur:
                row = await cur.fetchone()
        if row is None:
            return default
        return json.loads(row[0])

    async def delete(self, key: str) -> None:
        async with aiosqlite.connect(self._db_path) as db:
            await db.execute("DELETE FROM preferences WHERE key = ?", (key,))
            await db.commit()

    async def list(self) -> dict[str, Any]:
        async with aiosqlite.connect(self._db_path) as db:
            async with db.execute("SELECT key, value FROM preferences") as cur:
                rows = await cur.fetchall()
        return {row[0]: json.loads(row[1]) for row in rows}
