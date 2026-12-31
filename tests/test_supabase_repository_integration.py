"""Real PostgreSQL regression tests for the audit target-ID hotfix.

These tests only connect when AWD_TEST_DATABASE_URL is set, and refuse to run
against a non-loopback host. Use a disposable local Supabase/PostgreSQL database.
"""
from __future__ import annotations

import os
import uuid
from urllib.parse import urlparse

import pytest

psycopg = pytest.importorskip("psycopg")
from psycopg import sql
from psycopg.rows import dict_row

from src.supabase_repository import SupabaseTicketRepository


pytestmark = pytest.mark.postgres_integration


@pytest.fixture(scope="module")
def database_url() -> str:
    value = os.getenv("AWD_TEST_DATABASE_URL", "").strip()
    if not value:
        pytest.skip("AWD_TEST_DATABASE_URL is not configured; refusing implicit DB access")
    host = urlparse(value).hostname
    if host not in {"localhost", "127.0.0.1", "::1"}:
        pytest.fail(
            "PostgreSQL integration tests only allow a loopback database host; "
            "never point them at a hosted Supabase project."
        )
    return value


@pytest.fixture
def subjects(database_url: str):
    base = f"m1-test:{uuid.uuid4().hex}"
    values = [f"{base}:owner", f"{base}:reader", f"{base}:rollback"]
    yield values
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "DELETE FROM public.ticket_audit_events WHERE subject = ANY(%s)",
            (values,),
        )
        connection.execute(
            'DELETE FROM public.tickets WHERE "user" = ANY(%s)',
            (values,),
        )


@pytest.fixture
def repository(database_url: str) -> SupabaseTicketRepository:
    result = SupabaseTicketRepository(database_url, sslmode="disable")
    result.check_connection()
    return result


def _events(database_url: str, subject: str) -> list[dict]:
    with psycopg.connect(database_url, row_factory=dict_row) as connection:
        return connection.execute(
            """SELECT action, subject, target_id
               FROM public.ticket_audit_events
               WHERE subject = %s
               ORDER BY id""",
            (subject,),
        ).fetchall()


def test_owned_ticket_lookup_returns_ticket_and_audits_target(
    database_url: str, repository: SupabaseTicketRepository, subjects: list[str]
):
    owner = subjects[0]
    created = repository.create_ticket(owner, "VPN unavailable", "high")

    result = repository.get_ticket_for_user(created["id"], owner)

    assert result is not None
    assert result["id"] == created["id"]
    assert result["user"] == owner
    events = _events(database_url, owner)
    assert [(event["action"], event["target_id"]) for event in events] == [
        ("created", str(created["id"])),
        ("read_requested", str(created["id"])),
    ]


def test_unowned_ticket_lookup_is_non_disclosing_and_audited(
    database_url: str, repository: SupabaseTicketRepository, subjects: list[str]
):
    owner, reader = subjects[:2]
    created = repository.create_ticket(owner, "Private payroll issue", "high")

    result = repository.get_ticket_for_user(created["id"], reader)

    assert result is None
    reader_events = _events(database_url, reader)
    assert reader_events == [
        {
            "action": "read_requested",
            "subject": reader,
            "target_id": str(created["id"]),
        }
    ]


def test_missing_ticket_lookup_returns_none_and_audits_nonexistent_id(
    database_url: str, repository: SupabaseTicketRepository, subjects: list[str]
):
    actor = subjects[1]
    missing_id = 9_000_000_000_000_000_000 - int(uuid.uuid4().hex[:8], 16)

    with psycopg.connect(database_url) as connection:
        assert connection.execute(
            "SELECT 1 FROM public.tickets WHERE id = %s", (missing_id,)
        ).fetchone() is None

    result = repository.get_ticket_for_user(missing_id, actor)

    assert result is None
    assert _events(database_url, actor) == [
        {
            "action": "read_requested",
            "subject": actor,
            "target_id": str(missing_id),
        }
    ]


def test_audit_target_id_is_text_and_has_no_ticket_foreign_key(database_url: str):
    with psycopg.connect(database_url) as connection:
        columns = connection.execute(
            """SELECT column_name, data_type
               FROM information_schema.columns
               WHERE table_schema = 'public'
                 AND table_name = 'ticket_audit_events'"""
        ).fetchall()
        column_types = {row[0]: row[1] for row in columns}
        foreign_keys = connection.execute(
            """SELECT count(*)
               FROM pg_constraint
               WHERE conrelid = 'public.ticket_audit_events'::regclass
                 AND contype = 'f'"""
        ).fetchone()[0]

    assert column_types["target_id"] == "text"
    assert "ticket_id" not in column_types
    assert foreign_keys == 0


def test_ticket_creation_rolls_back_when_audit_insert_fails(
    database_url: str, repository: SupabaseTicketRepository, subjects: list[str]
):
    actor = subjects[2]
    constraint_name = f"m1_reject_created_{uuid.uuid4().hex[:12]}"

    with psycopg.connect(database_url) as connection:
        connection.execute(
            sql.SQL(
                "ALTER TABLE public.ticket_audit_events "
                "ADD CONSTRAINT {} CHECK (action <> 'created') NOT VALID"
            ).format(sql.Identifier(constraint_name))
        )

    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            repository.create_ticket(actor, "This write must roll back")

        with psycopg.connect(database_url) as connection:
            count = connection.execute(
                'SELECT count(*) FROM public.tickets WHERE "user" = %s',
                (actor,),
            ).fetchone()[0]
        assert count == 0
    finally:
        with psycopg.connect(database_url) as connection:
            connection.execute(
                sql.SQL("ALTER TABLE public.ticket_audit_events DROP CONSTRAINT {}")
                .format(sql.Identifier(constraint_name))
            )
