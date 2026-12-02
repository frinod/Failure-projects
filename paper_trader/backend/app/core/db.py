"""
app/core/db.py
==============
SQLite-backed key-value + table storage for persistence (replaces loose JSON).

Why SQLite: zero external service (stdlib sqlite3), survives restarts, handles
concurrent reads from the autonomous controller + API, and is a real database
(the earlier "DB-backed persistence" gap). JSON files remain supported as a
fallback import path, but the primary store is now SQLite.

Design: one file (data/paper_trader.db). A simple kv table stores JSON blobs
keyed by name (e.g. "portfolio", "optimized_params"); dedicated tables can be
added later. All operations never raise -- on any DB error they degrade to
no-op / None so persistence failure never crashes trading or analysis.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "paper_trader.db"
_lock = threading.Lock()
_conn: Optional[sqlite3.Connection] = None


def _connect(path: Optional[Path] = None) -> Optional[sqlite3.Connection]:
    global _conn
    if _conn is not None and path is None:
        return _conn
    try:
        p = path or _DB_PATH
        p.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(p), check_same_thread=False)
        conn.execute("CREATE TABLE IF NOT EXISTS kv "
                     "(key TEXT PRIMARY KEY, value TEXT, updated REAL)")
        conn.commit()
        if path is None:
            _conn = conn
        return conn
    except Exception as exc:  # noqa: BLE001
        logger.debug("db connect failed: %s", exc)
        return None


def kv_set(key: str, value: Any, conn: Optional[sqlite3.Connection] = None) -> bool:
    """Store a JSON-serialisable value under key. Returns success. Never raises."""
    import time
    c = conn or _connect()
    if c is None:
        return False
    try:
        with _lock:
            c.execute("INSERT INTO kv(key,value,updated) VALUES(?,?,?) "
                      "ON CONFLICT(key) DO UPDATE SET value=excluded.value, "
                      "updated=excluded.updated",
                      (key, json.dumps(value), time.time()))
            c.commit()
        return True
    except Exception as exc:  # noqa: BLE001
        logger.debug("kv_set(%s) failed: %s", key, exc)
        return False


def kv_get(key: str, default: Any = None,
           conn: Optional[sqlite3.Connection] = None) -> Any:
    """Load a value by key, or `default` if absent/corrupt. Never raises."""
    c = conn or _connect()
    if c is None:
        return default
    try:
        with _lock:
            row = c.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        return json.loads(row[0])
    except Exception as exc:  # noqa: BLE001
        logger.debug("kv_get(%s) failed: %s", key, exc)
        return default


def db_available() -> bool:
    return _connect() is not None


def reset_for_test(path: Path) -> sqlite3.Connection:
    """Return a fresh connection to a test DB (does not touch the singleton)."""
    return _connect(path=path)
