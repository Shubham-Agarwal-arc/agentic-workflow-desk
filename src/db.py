"""Small SQLite persistence layer for demo helpdesk tickets."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv

load_dotenv()

DB_PATH = Path(os.getenv("TICKET_DB_PATH", "data/helpdesk.db"))
VALID_PRIORITIES = {"low", "medium", "high"}


@contextmanager
def conn() -> Iterator[sqlite3.Connection]:
    """Yield an initialized SQLite connection and always close it."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user TEXT NOT NULL,
            issue TEXT NOT NULL,
            priority TEXT NOT NULL DEFAULT 'medium'
                CHECK(priority IN ('low', 'medium', 'high')),
            status TEXT NOT NULL DEFAULT 'open'
                CHECK(status IN ('open', 'in_progress', 'resolved', 'closed')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def create_ticket(user: str, issue: str, priority: str = "medium") -> dict:
    """Create a ticket and return its persisted representation."""
    user, issue = user.strip(), issue.strip()
    if not user:
        raise ValueError("user must not be empty")
    if not issue:
        raise ValueError("issue must not be empty")
    if priority not in VALID_PRIORITIES:
        raise ValueError("priority must be low, medium, or high")
    with conn() as connection:
        cursor = connection.execute(
            "INSERT INTO tickets(user, issue, priority) VALUES (?, ?, ?)",
            (user, issue, priority),
        )
        row = connection.execute(
            "SELECT * FROM tickets WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return dict(row)


def get_ticket(ticket_id: int) -> dict | None:
    """Return a ticket by numeric ID, or None when it does not exist."""
    with conn() as connection:
        row = connection.execute(
            "SELECT * FROM tickets WHERE id = ?", (ticket_id,)
        ).fetchone()
        return dict(row) if row else None


def list_tickets(user: str) -> list[dict]:
    """Return tickets belonging to an exact username, newest ID first."""
    with conn() as connection:
        rows = connection.execute(
            "SELECT * FROM tickets WHERE user = ? ORDER BY id DESC", (user,)
        ).fetchall()
        return [dict(row) for row in rows]
