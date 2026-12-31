"""Supabase Postgres-backed ticket repository.

The API authenticates users through Supabase Auth. This adapter connects to
Postgres using a server-side connection string; never expose that string to
the browser or commit it to source control.
"""
from __future__ import annotations

import os
from urllib.parse import urlparse
from datetime import date, datetime
from functools import lru_cache
from typing import Any

from src.db import MAX_ISSUE_LENGTH, MAX_USER_LENGTH, VALID_PRIORITIES, _validated_text


def _json_value(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _ticket(row: dict | None) -> dict | None:
    if row is None:
        return None
    return {key: _json_value(row[key]) for key in (
        "id", "user", "issue", "priority", "status", "created_at"
    )}


class SupabaseTicketRepository:
    """Postgres implementation preserving the existing ticket-tool contract."""

    def __init__(self, connection_string: str, *, sslmode: str = "require"):
        if not connection_string.startswith(("postgres://", "postgresql://")):
            raise RuntimeError("SUPABASE_DB_URL must be a PostgreSQL connection URL")
        if sslmode not in {"require", "verify-ca", "verify-full", "disable"}:
            raise RuntimeError("Unsupported PostgreSQL SSL mode")
        if sslmode == "disable" and urlparse(connection_string).hostname not in {
            "localhost", "127.0.0.1", "::1"
        }:
            raise RuntimeError("SSL may only be disabled for loopback PostgreSQL test databases")
        self.connection_string = connection_string
        self.sslmode = sslmode

    @classmethod
    def from_environment(cls) -> "SupabaseTicketRepository":
        value = os.getenv("SUPABASE_DB_URL", "").strip()
        if not value:
            raise RuntimeError("SUPABASE_DB_URL must be configured")
        return cls(value)

    def _connect(self):
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as error:
            raise RuntimeError(
                "Supabase Postgres storage requires psycopg. "
                "Install requirements.supabase.txt."
            ) from error
        return psycopg.connect(
            self.connection_string,
            sslmode=self.sslmode,
            connect_timeout=5,
            row_factory=dict_row,
        )

    def check_connection(self) -> None:
        with self._connect() as connection:
            connection.execute("select 1").fetchone()

    def create_ticket(self, user: str, issue: str, priority: str = "medium") -> dict:
        user = _validated_text(user, "user", MAX_USER_LENGTH)
        issue = _validated_text(issue, "issue", MAX_ISSUE_LENGTH)
        if not isinstance(priority, str) or priority not in VALID_PRIORITIES:
            raise ValueError("priority must be low, medium, or high")
        with self._connect() as connection:
            row = connection.execute(
                """insert into public.tickets ("user", issue, priority)
                   values (%s, %s, %s) returning *""",
                (user, issue, priority),
            ).fetchone()
            connection.execute(
                """insert into public.ticket_audit_events(action, subject, target_id)
                   values (%s, %s, %s)""",
                ("created", user, str(row["id"])),
            )
            return _ticket(row)

    def get_ticket(self, ticket_id: int) -> dict | None:
        self._validate_id(ticket_id)
        with self._connect() as connection:
            row = connection.execute(
                "select * from public.tickets where id = %s", (ticket_id,)
            ).fetchone()
            connection.execute(
                """insert into public.ticket_audit_events(action, subject, target_id)
                   values (%s, %s, %s)""",
                ("read_requested", str(ticket_id), str(ticket_id)),
            )
            return _ticket(row)

    def get_ticket_for_user(self, ticket_id: int, user: str) -> dict | None:
        self._validate_id(ticket_id)
        user = _validated_text(user, "user", MAX_USER_LENGTH)
        with self._connect() as connection:
            row = connection.execute(
                'select * from public.tickets where id = %s and "user" = %s',
                (ticket_id, user),
            ).fetchone()
            connection.execute(
                """insert into public.ticket_audit_events(action, subject, target_id)
                   values (%s, %s, %s)""",
                ("read_requested", user, str(ticket_id)),
            )
            return _ticket(row)

    def list_tickets(self, user: str) -> list[dict]:
        user = _validated_text(user, "user", MAX_USER_LENGTH)
        with self._connect() as connection:
            rows = connection.execute(
                'select * from public.tickets where "user" = %s order by id desc',
                (user,),
            ).fetchall()
            connection.execute(
                "insert into public.ticket_audit_events(action, subject) values (%s, %s)",
                ("listed", user),
            )
            return [_ticket(row) for row in rows]

    def list_audit_events(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """select id, action, subject, target_id, created_at
                   from public.ticket_audit_events order by id"""
            ).fetchall()
            return [{key: _json_value(value) for key, value in row.items()} for row in rows]

    @staticmethod
    def _validate_id(ticket_id: int) -> None:
        if isinstance(ticket_id, bool) or not isinstance(ticket_id, int) or ticket_id < 1:
            raise ValueError("ticket_id must be a positive integer")
