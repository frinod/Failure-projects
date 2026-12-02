from __future__ import annotations

import os
import aiosqlite

_SCHEMA = """
CREATE TABLE IF NOT EXISTS episodes (
    id          TEXT PRIMARY KEY,
    timestamp   DATETIME NOT NULL DEFAULT (datetime('now')),
    session_id  TEXT NOT NULL,
    type        TEXT NOT NULL DEFAULT 'conversation',
    summary     TEXT NOT NULL,
    content     TEXT,
    metadata    TEXT DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_episodes_timestamp ON episodes(timestamp);
CREATE INDEX IF NOT EXISTS idx_episodes_session   ON episodes(session_id);

CREATE VIRTUAL TABLE IF NOT EXISTS episodes_fts
    USING fts5(summary, content, content=episodes, content_rowid=rowid);

CREATE TRIGGER IF NOT EXISTS episodes_ai AFTER INSERT ON episodes BEGIN
    INSERT INTO episodes_fts(rowid, summary, content)
    VALUES (new.rowid, new.summary, new.content);
END;

CREATE TABLE IF NOT EXISTS preferences (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  DATETIME NOT NULL DEFAULT (datetime('now')),
    description TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS facts (
    id          TEXT PRIMARY KEY,
    created_at  DATETIME NOT NULL DEFAULT (datetime('now')),
    updated_at  DATETIME NOT NULL DEFAULT (datetime('now')),
    category    TEXT NOT NULL DEFAULT 'user_fact',
    key         TEXT,
    content     TEXT NOT NULL,
    confidence  REAL DEFAULT 1.0,
    source      TEXT DEFAULT 'conversation',
    expires_at  DATETIME
);

CREATE INDEX IF NOT EXISTS idx_facts_category ON facts(category);
CREATE INDEX IF NOT EXISTS idx_facts_key      ON facts(key);
"""


async def init_db(db_path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    async with aiosqlite.connect(db_path) as db:
        await db.executescript(_SCHEMA)
        await db.commit()
