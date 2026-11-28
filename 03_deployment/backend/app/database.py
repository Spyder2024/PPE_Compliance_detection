"""SQLite persistence layer configured with WAL mode for concurrent reads/writes."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

DB_PATH = Path(os.environ.get("DB_PATH", "/app/storage/db/ppe_compliance.db"))


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS violation_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                camera_id TEXT NOT NULL,
                track_id INTEGER NOT NULL,
                missing_ppe_json TEXT NOT NULL,
                confidence REAL NOT NULL,
                hysteresis_ratio REAL NOT NULL,
                snapshot_path TEXT NOT NULL,
                timestamp_utc TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at_utc TEXT NOT NULL,
                window_hours INTEGER NOT NULL,
                total_events INTEGER NOT NULL,
                summary_text TEXT NOT NULL
            )
            """
        )


def insert_event(event: dict[str, Any]) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO violation_events
                (camera_id, track_id, missing_ppe_json, confidence, hysteresis_ratio, snapshot_path, timestamp_utc)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["camera_id"],
                event["track_id"],
                json.dumps(event["missing_ppe"]),
                event["confidence"],
                event["hysteresis_ratio"],
                event["snapshot_path"],
                event["timestamp_utc"],
            ),
        )
        return int(cur.lastrowid)


def list_events(limit: int = 100, camera_id: str | None = None) -> list[dict[str, Any]]:
    query = "SELECT * FROM violation_events"
    params: list[Any] = []
    if camera_id:
        query += " WHERE camera_id = ?"
        params.append(camera_id)
    query += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    with get_conn() as conn:
        rows = conn.execute(query, params).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["missing_ppe"] = json.loads(item.pop("missing_ppe_json"))
        result.append(item)
    return result


def get_metrics() -> dict[str, Any]:
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) FROM violation_events").fetchone()[0]
        by_camera = conn.execute(
            "SELECT camera_id, COUNT(*) AS cnt FROM violation_events GROUP BY camera_id"
        ).fetchall()
    return {
        "total_events": int(total),
        "events_by_camera": {row["camera_id"]: int(row["cnt"]) for row in by_camera},
    }


def insert_audit_record(
    created_at_utc: str, window_hours: int, total_events: int, summary_text: str
) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO audit_records (created_at_utc, window_hours, total_events, summary_text)
            VALUES (?, ?, ?, ?)
            """,
            (created_at_utc, window_hours, total_events, summary_text),
        )
        return int(cur.lastrowid)
