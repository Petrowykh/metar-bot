"""Простая статистика использования бота (SQLite)."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "stats.db"


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                first_seen TEXT,
                last_seen TEXT,
                messages INTEGER DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                ts TEXT,
                kind TEXT,
                query TEXT
            )
        """)
        conn.commit()


def register_user(user_id: int, username: str | None, first_name: str | None) -> bool:
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as conn:
        row = conn.execute(
            "SELECT user_id FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE users SET last_seen = ?, messages = messages + 1 WHERE user_id = ?",
                (now, user_id),
            )
            conn.commit()
            return False
        conn.execute(
            "INSERT INTO users (user_id, username, first_name, first_seen, last_seen, messages) "
            "VALUES (?, ?, ?, ?, ?, 1)",
            (user_id, username, first_name, now, now),
        )
        conn.commit()
        return True


def log_request(user_id: int, kind: str, query: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO requests (user_id, ts, kind, query) VALUES (?, ?, ?, ?)",
            (user_id, now, kind, query),
        )
        conn.commit()


def get_stats() -> dict:
    with _conn() as conn:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total_messages = conn.execute("SELECT SUM(messages) FROM users").fetchone()[0] or 0
        total_requests = conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
        by_kind = conn.execute(
            "SELECT kind, COUNT(*) as cnt FROM requests GROUP BY kind"
        ).fetchall()
        top_users = conn.execute(
            "SELECT username, first_name, messages FROM users ORDER BY messages DESC LIMIT 5"
        ).fetchall()
        today = datetime.now(timezone.utc).date().isoformat()
        today_requests = conn.execute(
            "SELECT COUNT(*) FROM requests WHERE ts LIKE ?", (f"{today}%",)
        ).fetchone()[0]

    return {
        "total_users": total_users,
        "total_messages": total_messages,
        "total_requests": total_requests,
        "today_requests": today_requests,
        "by_kind": {row["kind"]: row["cnt"] for row in by_kind},
        "top_users": [dict(row) for row in top_users],
    }