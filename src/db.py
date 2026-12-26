"""Small SQLite persistence layer for demo helpdesk tickets."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Iterator

from dotenv import load_dotenv

load_dotenv()

DB_PATH = Path(os.getenv("TICKET_DB_PATH", "data/helpdesk.db"))
VALID_PRIORITIES = {"low", "medium", "high"}
MAX_USER_LENGTH = 100
MAX_ISSUE_LENGTH = 2000

@lru_cache(maxsize=1)
def _firestore_repository():
    """Create one process-local Firestore client when explicitly enabled."""
    from src.firestore_repository import FirestoreTicketRepository
    return FirestoreTicketRepository.from_environment()


def _firestore_backend():
    """Return the optional Firestore repository when explicitly configured."""
    if os.getenv("TICKET_STORAGE_BACKEND", "sqlite").strip().lower() != "firestore":
        return None
    return _firestore_repository()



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
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS ticket_audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            subject TEXT NOT NULL,
            ticket_id INTEGER,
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


def _validated_text(value: str, field: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field} must not be empty")
    if len(normalized) > maximum:
        raise ValueError(f"{field} must be at most {maximum} characters")
    return normalized


def create_ticket(user: str, issue: str, priority: str = "medium") -> dict:
    """Create a ticket and return its persisted representation."""
    backend = _firestore_backend()
    if backend is not None:
        return backend.create_ticket(user, issue, priority)
    user = _validated_text(user, "user", MAX_USER_LENGTH)
    issue = _validated_text(issue, "issue", MAX_ISSUE_LENGTH)
    if not isinstance(priority, str) or priority not in VALID_PRIORITIES:
        raise ValueError("priority must be low, medium, or high")
    with conn() as connection:
        cursor = connection.execute(
            "INSERT INTO tickets(user, issue, priority) VALUES (?, ?, ?)",
            (user, issue, priority),
        )
        ticket_id = cursor.lastrowid
        row = connection.execute(
            "SELECT * FROM tickets WHERE id = ?", (ticket_id,)
        ).fetchone()
        connection.execute(
            "INSERT INTO ticket_audit_events(action, subject, ticket_id) "
            "VALUES (?, ?, ?)",
            ("created", user, ticket_id),
        )
        return dict(row)


def get_ticket(ticket_id: int) -> dict | None:
    """Return a ticket by positive numeric ID, or None when it does not exist."""
    backend = _firestore_backend()
    if backend is not None:
        return backend.get_ticket(ticket_id)
    if isinstance(ticket_id, bool) or not isinstance(ticket_id, int) or ticket_id < 1:
        raise ValueError("ticket_id must be a positive integer")
    with conn() as connection:
        row = connection.execute(
            "SELECT * FROM tickets WHERE id = ?", (ticket_id,)
        ).fetchone()
        connection.execute(
            "INSERT INTO ticket_audit_events(action, subject, ticket_id) "
            "VALUES (?, ?, ?)",
            ("read_requested", str(ticket_id), ticket_id),
        )
        return dict(row) if row else None


def get_ticket_for_user(ticket_id: int, user: str) -> dict | None:
    """Return a ticket only when it belongs to the configured caller."""
    backend = _firestore_backend()
    if backend is not None:
        return backend.get_ticket_for_user(ticket_id, user)
    if isinstance(ticket_id, bool) or not isinstance(ticket_id, int) or ticket_id < 1:
        raise ValueError("ticket_id must be a positive integer")
    user = _validated_text(user, "user", MAX_USER_LENGTH)
    with conn() as connection:
        row = connection.execute(
            "SELECT * FROM tickets WHERE id = ? AND user = ?", (ticket_id, user)
        ).fetchone()
        connection.execute(
            "INSERT INTO ticket_audit_events(action, subject, ticket_id) "
            "VALUES (?, ?, ?)",
            ("read_requested", user, ticket_id),
        )
        return dict(row) if row else None


def list_tickets(user: str) -> list[dict]:
    """Return tickets belonging to an exact username, newest ID first."""
    backend = _firestore_backend()
    if backend is not None:
        return backend.list_tickets(user)
    user = _validated_text(user, "user", MAX_USER_LENGTH)
    with conn() as connection:
        rows = connection.execute(
            "SELECT * FROM tickets WHERE user = ? ORDER BY id DESC", (user,)
        ).fetchall()
        connection.execute(
            "INSERT INTO ticket_audit_events(action, subject) VALUES (?, ?)",
            ("listed", user),
        )
        return [dict(row) for row in rows]


def list_audit_events() -> list[dict]:
    """Return ticket audit events in insertion order."""
    backend = _firestore_backend()
    if backend is not None:
        return backend.list_audit_events()
    with conn() as connection:
        rows = connection.execute(
            "SELECT * FROM ticket_audit_events ORDER BY id"
        ).fetchall()
        return [dict(row) for row in rows]
