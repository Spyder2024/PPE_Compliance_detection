"""SQLite persistence layer configured with WAL mode for concurrent reads/writes."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

DEPLOYMENT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = DEPLOYMENT_ROOT / "storage" / "db" / "safety_events.db"


def get_db_path() -> Path:
    raw = os.environ.get("DATABASE_PATH") or os.environ.get("DB_PATH")
    return Path(raw) if raw else DEFAULT_DB_PATH


def _connect() -> sqlite3.Connection:
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT UNIQUE NOT NULL,
                camera_id TEXT NOT NULL,
                track_id TEXT NOT NULL,
                violation_type TEXT NOT NULL,
                confidence REAL NOT NULL,
                duration_sec REAL NOT NULL,
                snapshot_filename TEXT NOT NULL,
                severity TEXT NOT NULL DEFAULT 'WARNING',
                status TEXT NOT NULL DEFAULT 'NEW',
                audit_summary TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_events_camera_created ON events (camera_id, created_at);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_events_status_created ON events (status, created_at);"
        )


def get_journal_mode() -> str:
    with get_conn() as conn:
        row = conn.execute("PRAGMA journal_mode;").fetchone()
        return str(row[0]).lower() if row else "unknown"


def insert_event(event: dict[str, Any]) -> dict[str, Any]:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO events (
                event_id, camera_id, track_id, violation_type,
                confidence, duration_sec, snapshot_filename,
                severity, status, audit_summary, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["event_id"],
                event["camera_id"],
                event["track_id"],
                event["violation_type"],
                float(event["confidence"]),
                float(event["duration_sec"]),
                event["snapshot_filename"],
                event.get("severity", "WARNING"),
                event.get("status", "NEW"),
                event.get("audit_summary"),
                event["created_at"],
            ),
        )
        row = conn.execute("SELECT * FROM events WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


def get_event_by_event_id(event_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM events WHERE event_id = ?", (event_id,)).fetchone()
        return dict(row) if row else None


def bulk_update_event_triage(
    event_ids: list[str], status: str, audit_summary: str | None = None
) -> int:
    if not event_ids:
        return 0
    placeholders = ",".join("?" for _ in event_ids)
    with get_conn() as conn:
        if audit_summary is not None:
            cur = conn.execute(
                f"UPDATE events SET status = ?, audit_summary = ? WHERE event_id IN ({placeholders})",
                [status, audit_summary, *event_ids],
            )
        else:
            cur = conn.execute(
                f"UPDATE events SET status = ? WHERE event_id IN ({placeholders})",
                [status, *event_ids],
            )
        return int(cur.rowcount)


def delete_events(
    event_ids: list[str] | None = None, clear_all: bool = False
) -> tuple[int, list[str]]:
    with get_conn() as conn:
        if clear_all:
            rows = conn.execute("SELECT snapshot_filename FROM events").fetchall()
            snapshots = [str(r["snapshot_filename"]) for r in rows if r["snapshot_filename"]]
            cur = conn.execute("DELETE FROM events")
            return int(cur.rowcount), snapshots
        if not event_ids:
            return 0, []
        placeholders = ",".join("?" for _ in event_ids)
        rows = conn.execute(
            f"SELECT snapshot_filename FROM events WHERE event_id IN ({placeholders})",
            event_ids,
        ).fetchall()
        snapshots = [str(r["snapshot_filename"]) for r in rows if r["snapshot_filename"]]
        cur = conn.execute(
            f"DELETE FROM events WHERE event_id IN ({placeholders})",
            event_ids,
        )
        return int(cur.rowcount), snapshots


def list_events(
    *,
    camera_id: str | None = None,
    violation_type: str | None = None,
    status: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if camera_id:
        clauses.append("camera_id = ?")
        params.append(camera_id)
    if violation_type:
        clauses.append("violation_type = ?")
        params.append(violation_type)
    if status:
        clauses.append("status = ?")
        params.append(status)

    query = "SELECT * FROM events"
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    with get_conn() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def update_event_triage(
    event_id: str, status: str, audit_summary: str | None = None
) -> dict[str, Any] | None:
    with get_conn() as conn:
        if audit_summary is not None:
            cur = conn.execute(
                "UPDATE events SET status = ?, audit_summary = ? WHERE event_id = ?",
                (status, audit_summary, event_id),
            )
        else:
            cur = conn.execute(
                "UPDATE events SET status = ? WHERE event_id = ?",
                (status, event_id),
            )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM events WHERE event_id = ?", (event_id,)).fetchone()
        return dict(row) if row else None


def bulk_update_event_triage(
    event_ids: list[str], status: str, audit_summary: str | None = None
) -> int:
    if not event_ids:
        return 0
    placeholders = ",".join("?" for _ in event_ids)
    with get_conn() as conn:
        if audit_summary is not None:
            cur = conn.execute(
                f"UPDATE events SET status = ?, audit_summary = ? WHERE event_id IN ({placeholders})",
                [status, audit_summary, *event_ids],
            )
        else:
            cur = conn.execute(
                f"UPDATE events SET status = ? WHERE event_id IN ({placeholders})",
                [status, *event_ids],
            )
        return int(cur.rowcount)


def delete_events(
    event_ids: list[str] | None = None, clear_all: bool = False
) -> tuple[int, list[str]]:
    with get_conn() as conn:
        if clear_all:
            rows = conn.execute("SELECT snapshot_filename FROM events").fetchall()
            snapshots = [str(r["snapshot_filename"]) for r in rows if r["snapshot_filename"]]
            cur = conn.execute("DELETE FROM events")
            return int(cur.rowcount), snapshots
        if not event_ids:
            return 0, []
        placeholders = ",".join("?" for _ in event_ids)
        rows = conn.execute(
            f"SELECT snapshot_filename FROM events WHERE event_id IN ({placeholders})",
            event_ids,
        ).fetchall()
        snapshots = [str(r["snapshot_filename"]) for r in rows if r["snapshot_filename"]]
        cur = conn.execute(
            f"DELETE FROM events WHERE event_id IN ({placeholders})",
            event_ids,
        )
        return int(cur.rowcount), snapshots


def get_total_events_count() -> int:
    with get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM events").fetchone()[0])


def get_stats() -> dict[str, Any]:
    with get_conn() as conn:
        total = int(conn.execute("SELECT COUNT(*) FROM events").fetchone()[0])
        unack = int(
            conn.execute("SELECT COUNT(*) FROM events WHERE status = 'NEW'").fetchone()[0]
        )
        fp_count = int(
            conn.execute("SELECT COUNT(*) FROM events WHERE status = 'FALSE_POSITIVE'").fetchone()[0]
        )
        triaged = int(
            conn.execute("SELECT COUNT(*) FROM events WHERE status != 'NEW'").fetchone()[0]
        )

        by_violation_rows = conn.execute(
            "SELECT violation_type, COUNT(*) AS cnt FROM events GROUP BY violation_type ORDER BY cnt DESC"
        ).fetchall()
        by_camera_rows = conn.execute(
            "SELECT camera_id, COUNT(*) AS cnt FROM events GROUP BY camera_id ORDER BY cnt DESC"
        ).fetchall()
        by_severity_rows = conn.execute(
            "SELECT severity, COUNT(*) AS cnt FROM events GROUP BY severity ORDER BY cnt DESC"
        ).fetchall()
        hourly_rows = conn.execute(
            """
            SELECT substr(created_at, 1, 13) || ':00Z' AS hour_bucket, COUNT(*) AS cnt
            FROM events
            GROUP BY hour_bucket
            ORDER BY hour_bucket ASC
            """
        ).fetchall()

    fp_rate = round((fp_count / total) * 100.0, 2) if total > 0 else 0.0
    return {
        "total_events": total,
        "active_unacknowledged": unack,
        "false_positive_count": fp_count,
        "triaged_count": triaged,
        "false_positive_rate_pct": fp_rate,
        "by_violation_type": {str(r["violation_type"]): int(r["cnt"]) for r in by_violation_rows},
        "by_camera": {str(r["camera_id"]): int(r["cnt"]) for r in by_camera_rows},
        "by_severity": {str(r["severity"]): int(r["cnt"]) for r in by_severity_rows},
        "hourly_trend": [
            {"hour": str(r["hour_bucket"]), "count": int(r["cnt"])} for r in hourly_rows
        ],
    }
