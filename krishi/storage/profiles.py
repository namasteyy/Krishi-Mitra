"""Farmer profiles keyed by phone number, so repeat callers aren't asked their district again.

SQLite is enough for a single server. For several servers, point DB_PATH at shared storage
or replace these functions with a Postgres implementation — callers only use get/save.
"""

import json
import sqlite3
import threading
import time

from krishi import config

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None
FIELDS = ("name", "district", "state", "crops", "language")


def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
        _conn.execute(
            """CREATE TABLE IF NOT EXISTS farmers (
                phone TEXT PRIMARY KEY,
                data TEXT NOT NULL,
                calls INTEGER NOT NULL DEFAULT 0,
                updated_at REAL NOT NULL
            )"""
        )
        _conn.commit()
    return _conn


def reset_for_tests(path: str) -> None:
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = None
        config.DB_PATH = path


def get(phone: str) -> dict:
    if not phone:
        return {}
    with _lock:
        row = _db().execute("SELECT data, calls FROM farmers WHERE phone = ?", (phone,)).fetchone()
    if not row:
        return {}
    data = json.loads(row[0])
    data["calls"] = row[1]
    return data


def save(phone: str, **fields) -> dict:
    """Merge non-empty fields into the stored profile and return it."""
    if not phone:
        return {}
    current = get(phone)
    current.pop("calls", None)
    for k in FIELDS:
        v = fields.get(k)
        if v is not None and str(v).strip():
            current[k] = str(v).strip()
    with _lock:
        db = _db()
        db.execute(
            """INSERT INTO farmers (phone, data, calls, updated_at) VALUES (?, ?, 0, ?)
               ON CONFLICT(phone) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at""",
            (phone, json.dumps(current, ensure_ascii=False), time.time()),
        )
        db.commit()
    return current


def record_call(phone: str) -> None:
    if not phone:
        return
    with _lock:
        db = _db()
        db.execute(
            """INSERT INTO farmers (phone, data, calls, updated_at) VALUES (?, '{}', 1, ?)
               ON CONFLICT(phone) DO UPDATE SET calls = calls + 1, updated_at = excluded.updated_at""",
            (phone, time.time()),
        )
        db.commit()
