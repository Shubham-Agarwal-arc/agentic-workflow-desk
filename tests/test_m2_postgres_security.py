"""Local PostgreSQL tests for M2 tenant isolation and least-privilege security."""

from __future__ import annotations

import hashlib
import os
import secrets
import uuid
from uuid import UUID
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date
from urllib.parse import urlparse

import pytest

# The general fast-test job intentionally does not install the optional
# PostgreSQL driver. The dedicated M2 job installs it and runs this module.
psycopg = pytest.importorskip("psycopg")
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row


pytestmark = [pytest.mark.m2_security, pytest.mark.postgres_integration]


def _admin_url() -> str:
    value = os.getenv("AWD_TEST_DATABASE_URL", "").strip()
    if not value:
        pytest.skip("AWD_TEST_DATABASE_URL is required for M2 PostgreSQL tests")
    if urlparse(value).hostname not in {"localhost", "127.0.0.1", "::1"}:
        pytest.fail("M2 tests refuse to connect to a non-loopback database")
    return value


@pytest.fixture(scope="module")
def tenant_db():
    admin_url = _admin_url()
    password = secrets.token_urlsafe(32)

    # A random, per-test-run credential is never printed or persisted. The
    # migration deliberately leaves app_api without a configured password;
    # deployment credentials are a separate human-managed handoff item.
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(
            sql.SQL(
                "ALTER ROLE app_api PASSWORD {}"
            ).format(sql.Literal(password))
        )

    app_url = make_conninfo(admin_url, user="app_api", password=password)
    ids = {
        "org_a": uuid.uuid4(),
        "org_b": uuid.uuid4(),
        "requester": uuid.uuid4(),
        "agent": uuid.uuid4(),
        "admin": uuid.uuid4(),
        "owner_a": uuid.uuid4(),
        "owner_b": uuid.uuid4(),
        "foreign_member": uuid.uuid4(),
        "invitee": uuid.uuid4(),
        "new_org_user": uuid.uuid4(),
        "conversation_a": uuid.uuid4(),
        "conversation_b": uuid.uuid4(),
        "ticket_a": uuid.uuid4(),
        "ticket_b": uuid.uuid4(),
        "doc_published": uuid.uuid4(),
        "doc_draft": uuid.uuid4(),
        "doc_b": uuid.uuid4(),
        "invite_hash": hashlib.sha256(b"m2-one-time-invitation").hexdigest(),
    }
    ids["slug_a"] = f"m2-a-{uuid.uuid4().hex[:12]}"
    ids["slug_b"] = f"m2-b-{uuid.uuid4().hex[:12]}"
    ids["slug_new"] = f"m2-new-{uuid.uuid4().hex[:12]}"

    users = {
        "requester": "requester@m2.example.test",
        "agent": "agent@m2.example.test",
        "admin": "admin@m2.example.test",
        "owner_a": "owner-a@m2.example.test",
        "owner_b": "owner-b@m2.example.test",
        "foreign_member": "foreign-member@m2.example.test",
        "invitee": "invitee@m2.example.test",
        "new_org_user": "new-org@m2.example.test",
    }

    with psycopg.connect(admin_url) as admin:
        for key, email in users.items():
            admin.execute(
                """INSERT INTO auth.users
                   (id, aud, role, email, email_confirmed_at, created_at, updated_at)
                   VALUES (%s, 'authenticated', 'authenticated', %s, now(), now(), now())
                   ON CONFLICT (id) DO NOTHING""",
                (ids[key], email),
            )
            admin.execute(
                """INSERT INTO public.profiles(user_id, display_name)
                   VALUES (%s, %s) ON CONFLICT (user_id) DO NOTHING""",
                (ids[key], key.replace("_", " ").title()),
            )

        admin.execute(
            """INSERT INTO public.organizations(id, name, slug)
               VALUES (%s, 'M2 Alpha', %s), (%s, 'M2 Beta', %s)""",
            (ids["org_a"], ids["slug_a"], ids["org_b"], ids["slug_b"]),
        )
        admin.cursor().executemany(
            """INSERT INTO public.memberships(org_id, user_id, role, status)
               VALUES (%s, %s, %s, 'active')""",
            [
                (ids["org_a"], ids["requester"], "requester"),
                (ids["org_a"], ids["agent"], "agent"),
                (ids["org_a"], ids["admin"], "admin"),
                (ids["org_a"], ids["owner_a"], "owner"),
                (ids["org_b"], ids["owner_b"], "owner"),
                (ids["org_b"], ids["foreign_member"], "agent"),
            ],
        )
        admin.execute(
            """INSERT INTO public.invitations
               (org_id, email, role, token_hash, created_by, expires_at)
               VALUES (%s, %s, 'agent', %s, %s, now() + interval '7 days')""",
            (
                ids["org_a"],
                users["invitee"],
                ids["invite_hash"],
                ids["admin"],
            ),
        )
        admin.execute(
            """INSERT INTO public.invitations
               (org_id, email, role, token_hash, created_by, expires_at)
               VALUES (%s, 'beta-invite@m2.example.test', 'requester', %s, %s,
                       now() + interval '7 days')""",
            (ids["org_b"], hashlib.sha256(b"m2-beta-invite").hexdigest(), ids["owner_b"]),
        )
        admin.execute(
            """INSERT INTO public.conversations(id, org_id, user_id, title)
               VALUES (%s, %s, %s, 'Alpha conversation'),
                      (%s, %s, %s, 'Beta conversation')""",
            (
                ids["conversation_a"], ids["org_a"], ids["requester"],
                ids["conversation_b"], ids["org_b"], ids["owner_b"],
            ),
        )
        admin.cursor().executemany(
            """INSERT INTO public.messages(org_id, conversation_id, user_id, role, content)
               VALUES (%s, %s, %s, %s, %s)""",
            [
                (ids["org_a"], ids["conversation_a"], ids["requester"], "user", "VPN issue"),
                (ids["org_a"], ids["conversation_a"], ids["requester"], "assistant", "Try the VPN guide."),
                (ids["org_b"], ids["conversation_b"], ids["owner_b"], "user", "Beta secret"),
            ],
        )
        admin.execute(
            """INSERT INTO public.pending_actions
               (org_id, user_id, conversation_id, type, payload, expires_at)
               VALUES (%s, %s, %s, 'draft_ticket', '{"title":"VPN"}'::jsonb,
                       now() + interval '15 minutes')""",
            (ids["org_a"], ids["requester"], ids["conversation_a"]),
        )
        admin.execute(
            """INSERT INTO public.pending_actions
               (org_id, user_id, conversation_id, type, payload, expires_at)
               VALUES (%s, %s, %s, 'draft_ticket', '{"title":"Beta"}'::jsonb,
                       now() + interval '15 minutes')""",
            (ids["org_b"], ids["owner_b"], ids["conversation_b"]),
        )
        admin.cursor().executemany(
            """INSERT INTO public.tickets
               (id, org_id, number, requester_id, title, description, priority, status)
               VALUES (%s, %s, 1, %s, %s, 'Private issue details', 'medium', 'open')""",
            [
                (ids["ticket_a"], ids["org_a"], ids["requester"], "Alpha ticket"),
                (ids["ticket_b"], ids["org_b"], ids["owner_b"], "Beta ticket"),
            ],
        )
        admin.cursor().executemany(
            """INSERT INTO public.ticket_comments
               (org_id, ticket_id, author_id, body, internal)
               VALUES (%s, %s, %s, %s, %s)""",
            [
                (ids["org_a"], ids["ticket_a"], ids["requester"], "Public update", False),
                (ids["org_a"], ids["ticket_a"], ids["agent"], "Internal note", True),
                (ids["org_b"], ids["ticket_b"], ids["owner_b"], "Beta note", False),
            ],
        )
        admin.cursor().executemany(
            """INSERT INTO public.kb_documents(id, org_id, title, owner_id, status)
               VALUES (%s, %s, %s, %s, %s)""",
            [
                (ids["doc_published"], ids["org_a"], "Published guide", ids["admin"], "published"),
                (ids["doc_draft"], ids["org_a"], "Draft guide", ids["admin"], "draft"),
                (ids["doc_b"], ids["org_b"], "Beta guide", ids["owner_b"], "published"),
            ],
        )
        zero_vector = "[" + ",".join(["0"] * 384) + "]"
        admin.cursor().executemany(
            """INSERT INTO public.kb_chunks
               (org_id, document_id, version, ordinal, content, embedding, tsv)
               VALUES (%s, %s, 1, 0, %s, %s::extensions.vector, 'vpn'::tsvector)""",
            [
                (ids["org_a"], ids["doc_published"], "Published passage", zero_vector),
                (ids["org_a"], ids["doc_draft"], "Draft passage", zero_vector),
                (ids["org_b"], ids["doc_b"], "Beta private passage", zero_vector),
            ],
        )
        admin.execute(
            """INSERT INTO public.idempotency_keys
               (org_id, user_id, key, request_hash, expires_at)
               VALUES (%s, %s, 'm2-key', %s, now() + interval '1 day')""",
            (ids["org_a"], ids["requester"], hashlib.sha256(b"m2-request").hexdigest()),
        )
        admin.cursor().executemany(
            """INSERT INTO public.idempotency_keys
               (org_id, user_id, key, request_hash, expires_at)
               VALUES (%s, %s, %s, %s, now() + interval '1 day')""",
            [
                (ids["org_b"], ids["owner_b"], "beta-key", hashlib.sha256(b"beta-request").hexdigest()),
            ],
        )
        admin.cursor().executemany(
            """INSERT INTO public.audit_events
               (org_id, actor_id, action, target_type, target_id, outcome)
               VALUES (%s, %s, 'ticket.read', 'ticket', %s, 'success')""",
            [
                (ids["org_a"], ids["requester"], "missing-ticket-123"),
                (ids["org_b"], ids["owner_b"], "beta-ticket-2"),
            ],
        )
        admin.execute(
            """INSERT INTO public.usage_daily
               (org_id, user_id, day, requests, input_tokens, output_tokens)
               VALUES (%s, %s, %s, 2, 30, 40)""",
            (ids["org_a"], ids["requester"], date.today()),
        )
        admin.execute(
            """INSERT INTO public.usage_daily
               (org_id, user_id, day, requests, input_tokens, output_tokens)
               VALUES (%s, %s, %s, 1, 10, 12)""",
            (ids["org_b"], ids["owner_b"], date.today()),
        )
        admin.cursor().executemany(
            """INSERT INTO public.email_outbox
               (org_id, to_user_id, to_email, template, payload)
               VALUES (%s, %s, %s, 'ticket_created', '{}'::jsonb)""",
            [
                (ids["org_a"], ids["agent"], users["agent"]),
                (ids["org_b"], ids["owner_b"], users["owner_b"]),
            ],
        )

    # Seeded fixture ticket uses number 1; the service allocator starts at 2.
    with psycopg.connect(admin_url) as admin:
        admin.execute(
            "UPDATE public.organizations SET next_ticket_number = 2 WHERE id = %s",
            (ids["org_a"],),
        )

    return {"admin_url": admin_url, "app_url": app_url, "ids": ids, "users": users}


@contextmanager
def _api(tenant_db, user_id, org_id):
    conn = psycopg.connect(tenant_db["app_url"], row_factory=dict_row)
    try:
        conn.execute(
            """SELECT set_config('app.user_id', %s, true),
                      set_config('app.org_id', %s, true)""",
            (str(user_id), "" if org_id is None else str(org_id)),
        )
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def _count(conn, table: str) -> int:
    return conn.execute(f"SELECT count(*) AS n FROM public.{table}").fetchone()["n"]


def _create_test_member(tenant_db, org_id, *, role="requester"):
    """Create an isolated Auth user/member for stateful quota tests."""
    user_id = uuid.uuid4()
    email = f"quota-{user_id.hex}@example.test"
    with psycopg.connect(tenant_db["admin_url"]) as admin:
        admin.execute(
            """INSERT INTO auth.users
               (id, aud, role, email, email_confirmed_at, created_at, updated_at)
               VALUES (%s, 'authenticated', 'authenticated', %s, now(), now(), now())""",
            (user_id, email),
        )
        admin.execute(
            "INSERT INTO public.profiles(user_id, display_name) VALUES (%s, %s)",
            (user_id, "Quota Test"),
        )
        admin.execute(
            """INSERT INTO public.memberships(org_id, user_id, role, status)
               VALUES (%s, %s, %s, 'active')""",
            (org_id, user_id, role),
        )
    return user_id


def _quota_snapshot(tenant_db, org_id, user_id):
    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        rows = admin.execute(
            """SELECT scope, sum(requests) AS requests FROM public.quota_counters
               WHERE org_id = %s AND (
                 (scope IN ('user_minute', 'user_day') AND subject_id = %s)
                 OR (scope = 'org_day' AND subject_id = %s)
               ) GROUP BY scope""",
            (org_id, user_id, org_id),
        ).fetchall()
    return {row["scope"]: row["requests"] for row in rows}


def test_app_api_is_a_non_owner_non_bypass_role_and_all_tenant_tables_force_rls(tenant_db):
    with psycopg.connect(tenant_db["app_url"], row_factory=dict_row) as conn:
        role = conn.execute(
            """SELECT current_user,
                      (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) AS superuser,
                      (SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user) AS bypassrls"""
        ).fetchone()
        assert role == {"current_user": "app_api", "superuser": False, "bypassrls": False}

        tables = [
            "organizations", "profiles", "memberships", "invitations", "conversations", "messages",
            "pending_actions", "tickets", "ticket_comments", "kb_documents", "kb_chunks",
            "idempotency_keys", "audit_events", "usage_daily", "email_outbox",
        ]
        rows = conn.execute(
            """SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
                      pg_catalog.pg_get_userbyid(c.relowner) AS owner
               FROM pg_catalog.pg_class c
               WHERE c.relnamespace = 'public'::regnamespace
                 AND c.relname = ANY(%s)""",
            (tables,),
        ).fetchall()
        assert {r["relname"] for r in rows} == set(tables)
        assert all(r["relrowsecurity"] and r["relforcerowsecurity"] for r in rows)
        assert all(r["owner"] != "app_api" for r in rows)

        for role_name in ("anon", "authenticated"):
            for table in tables:
                assert not conn.execute(
                    "SELECT has_table_privilege(%s, %s, 'SELECT') AS allowed",
                    (role_name, f"public.{table}"),
                ).fetchone()["allowed"]

        assert conn.execute(
            "SELECT has_table_privilege('app_api', 'public.audit_events', 'UPDATE') AS allowed"
        ).fetchone()["allowed"] is False
        assert conn.execute(
            "SELECT has_table_privilege('app_api', 'public.audit_events', 'DELETE') AS allowed"
        ).fetchone()["allowed"] is False
        assert conn.execute(
            "SELECT has_table_privilege('app_api', 'public.audit_events', 'INSERT') AS allowed"
        ).fetchone()["allowed"] is True
        assert conn.execute(
            "SELECT has_table_privilege('app_api', 'public.email_outbox', 'SELECT') AS allowed"
        ).fetchone()["allowed"] is False


def test_requester_isolated_across_all_tenant_tables_and_private_content(tenant_db):
    ids = tenant_db["ids"]
    with _api(tenant_db, ids["requester"], ids["org_a"]) as conn:
        assert conn.execute("SELECT current_user").fetchone()["current_user"] == "app_api"
        assert conn.execute("SELECT app.role() AS role").fetchone()["role"] == "requester"
        assert _count(conn, "organizations") == 1
        assert _count(conn, "memberships") == 1
        assert _count(conn, "invitations") == 0
        assert _count(conn, "conversations") == 1
        assert _count(conn, "messages") == 2
        assert _count(conn, "pending_actions") == 1
        assert _count(conn, "tickets") == 1
        assert _count(conn, "ticket_comments") == 1
        assert _count(conn, "kb_documents") == 1
        assert _count(conn, "kb_chunks") == 1
        assert _count(conn, "idempotency_keys") == 1
        assert _count(conn, "audit_events") == 0
        assert _count(conn, "usage_daily") == 1
        assert _count(conn, "profiles") == 1
        assert conn.execute(
            "SELECT user_id FROM public.profiles WHERE user_id = %s", (ids["owner_b"],)
        ).fetchone() is None
        for table in (
            "memberships", "invitations", "conversations", "messages",
            "pending_actions", "tickets", "ticket_comments", "kb_documents", "kb_chunks",
            "idempotency_keys", "audit_events", "usage_daily",
        ):
            assert conn.execute(
                f"SELECT count(*) AS n FROM public.{table} WHERE org_id = %s",
                (ids["org_b"],),
            ).fetchone()["n"] == 0, table
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                conn.execute("SELECT count(*) FROM public.email_outbox").fetchone()


def test_agent_can_read_org_queue_internal_notes_and_drafts_but_not_another_org(tenant_db):
    ids = tenant_db["ids"]
    with _api(tenant_db, ids["agent"], ids["org_a"]) as conn:
        assert conn.execute("SELECT app.role() AS role").fetchone()["role"] == "agent"
        assert _count(conn, "tickets") == 1
        assert _count(conn, "ticket_comments") == 2
        assert _count(conn, "kb_documents") == 1
        assert _count(conn, "kb_chunks") == 1
        assert _count(conn, "conversations") == 1
        assert _count(conn, "messages") == 2


def test_admin_can_review_members_and_audit_but_cannot_change_an_owner_role(tenant_db):
    ids = tenant_db["ids"]
    with _api(tenant_db, ids["admin"], ids["org_a"]) as conn:
        assert conn.execute("SELECT app.role() AS role").fetchone()["role"] == "admin"
        assert _count(conn, "memberships") == 4
        assert _count(conn, "invitations") == 1
        assert _count(conn, "audit_events") == 1
        assert _count(conn, "usage_daily") == 1
        assert _count(conn, "organizations") == 1
        changed = conn.execute(
            """UPDATE public.memberships SET role = 'admin'
               WHERE org_id = %s AND user_id = %s""",
            (ids["org_a"], ids["owner_a"]),
        )
        assert changed.rowcount == 0


def test_requester_cannot_read_or_mutate_another_org_ticket(tenant_db):
    ids = tenant_db["ids"]
    with _api(tenant_db, ids["requester"], ids["org_a"]) as conn:
        row = conn.execute(
            "SELECT id FROM public.tickets WHERE id = %s", (ids["ticket_b"],)
        ).fetchone()
        assert row is None
        updated = conn.execute(
            "UPDATE public.tickets SET title = 'stolen' WHERE id = %s",
            (ids["ticket_b"],),
        )
        assert updated.rowcount == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                conn.execute(
                    """INSERT INTO public.tickets
                       (org_id, number, requester_id, title, description)
                       VALUES (%s, 99, %s, 'cross tenant', 'should be denied')""",
                    (ids["org_b"], ids["owner_b"]),
                )


def test_requester_cannot_rewrite_ticket_content_or_assignment(tenant_db):
    ids = tenant_db["ids"]
    with _api(tenant_db, ids["requester"], ids["org_a"]) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                conn.execute(
                    "UPDATE public.tickets SET title = 'rewritten' WHERE id = %s",
                    (ids["ticket_a"],),
                )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction():
                conn.execute(
                    "UPDATE public.tickets SET assignee_id = %s WHERE id = %s",
                    (ids["agent"], ids["ticket_a"]),
                )


def test_cross_organization_composite_foreign_keys_reject_mismatched_children(tenant_db):
    ids = tenant_db["ids"]
    attempts = [
        (
            """INSERT INTO public.invitations
               (org_id, email, role, token_hash, created_by, expires_at)
               VALUES (%s, 'x@example.test', 'agent', %s, %s, now() + interval '1 day')""",
            (ids["org_a"], hashlib.sha256(uuid.uuid4().bytes).hexdigest(), ids["owner_b"]),
        ),
        (
            "INSERT INTO public.conversations(org_id, user_id) VALUES (%s, %s)",
            (ids["org_a"], ids["owner_b"]),
        ),
        (
            """INSERT INTO public.messages(org_id, conversation_id, user_id, role, content)
               VALUES (%s, %s, %s, 'user', 'cross org')""",
            (ids["org_a"], ids["conversation_b"], ids["requester"]),
        ),
        (
            """INSERT INTO public.pending_actions
               (org_id, user_id, conversation_id, type, payload, expires_at)
               VALUES (%s, %s, %s, 'draft_ticket', '{}'::jsonb, now() + interval '1 minute')""",
            (ids["org_a"], ids["requester"], ids["conversation_b"]),
        ),
        (
            """INSERT INTO public.tickets(org_id, number, requester_id, title, description)
               VALUES (%s, 88, %s, 'cross org', 'cross org')""",
            (ids["org_a"], ids["owner_b"]),
        ),
        (
            """INSERT INTO public.ticket_comments(org_id, ticket_id, body)
               VALUES (%s, %s, 'cross org')""",
            (ids["org_a"], ids["ticket_b"]),
        ),
        (
            """INSERT INTO public.kb_documents(org_id, title, owner_id)
               VALUES (%s, 'cross org', %s)""",
            (ids["org_a"], ids["owner_b"]),
        ),
        (
            """INSERT INTO public.kb_chunks(org_id, document_id, version, ordinal, content)
               VALUES (%s, %s, 1, 9, 'cross org')""",
            (ids["org_a"], ids["doc_b"]),
        ),
        (
            """INSERT INTO public.idempotency_keys
               (org_id, user_id, key, request_hash, expires_at)
               VALUES (%s, %s, 'cross-org', %s, now() + interval '1 day')""",
            (ids["org_a"], ids["owner_b"], hashlib.sha256(b"cross-org").hexdigest()),
        ),
        (
            """INSERT INTO public.audit_events
               (org_id, actor_id, action, target_type)
               VALUES (%s, %s, 'cross-org', 'ticket')""",
            (ids["org_a"], ids["owner_b"]),
        ),
        (
            """INSERT INTO public.usage_daily(org_id, user_id, day)
               VALUES (%s, %s, current_date)""",
            (ids["org_a"], ids["owner_b"]),
        ),
        (
            """INSERT INTO public.email_outbox(org_id, to_user_id, to_email, template)
               VALUES (%s, %s, 'owner-b@m2.example.test', 'invite')""",
            (ids["org_a"], ids["owner_b"]),
        ),
    ]
    # Each statement gets its own savepoint so one expected FK error does not
    # prevent the rest of the composite-key paths from being exercised.
    with psycopg.connect(tenant_db["admin_url"]) as admin:
        for statement, params in attempts:
            with admin.transaction():
                with pytest.raises(psycopg.errors.ForeignKeyViolation):
                    admin.execute(statement, params)


def test_owner_cannot_remove_the_last_active_owner(tenant_db):
    ids = tenant_db["ids"]
    with _api(tenant_db, ids["owner_b"], ids["org_b"]) as conn:
        with pytest.raises(psycopg.errors.CheckViolation):
            with conn.transaction():
                conn.execute(
                    """UPDATE public.memberships SET role = 'admin'
                       WHERE org_id = %s AND user_id = %s""",
                    (ids["org_b"], ids["owner_b"]),
                )
    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        count = admin.execute(
            """SELECT count(*) AS n FROM public.memberships
               WHERE org_id = %s AND role = 'owner' AND status = 'active'""",
            (ids["org_b"],),
        ).fetchone()["n"]
        assert count == 1


def test_transaction_local_identity_context_does_not_survive_pool_reuse(tenant_db):
    ids = tenant_db["ids"]
    with psycopg.connect(tenant_db["app_url"], row_factory=dict_row) as conn:
        with conn.transaction():
            conn.execute(
                """SELECT set_config('app.user_id', %s, true),
                          set_config('app.org_id', %s, true)""",
                (str(ids["requester"]), str(ids["org_a"])),
            )
            assert conn.execute("SELECT app.role() AS role").fetchone()["role"] == "requester"
        cleared = conn.execute(
            """SELECT app.uid() AS user_id, app.org_id() AS org_id,
                      app.role() AS role"""
        ).fetchone()
        assert cleared == {"user_id": None, "org_id": None, "role": None}


def test_organization_bootstrap_function_creates_the_first_owner_membership(tenant_db):
    ids = tenant_db["ids"]
    with _api(tenant_db, ids["new_org_user"], None) as conn:
        new_org = conn.execute(
            "SELECT app.create_organization(%s, %s) AS org_id",
            ("New workspace", ids["slug_new"]),
        ).fetchone()["org_id"]
        assert new_org is not None
        assert conn.execute("SELECT app.role() AS role").fetchone()["role"] is None
        # No org context was supplied to this transaction.
    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        row = admin.execute(
            """SELECT role, status FROM public.memberships
               WHERE org_id = %s AND user_id = %s""",
            (new_org, ids["new_org_user"]),
        ).fetchone()
        assert row == {"role": "owner", "status": "active"}


def test_invitation_acceptance_is_email_bound_and_single_use(tenant_db):
    ids = tenant_db["ids"]
    with _api(tenant_db, ids["owner_b"], None) as wrong_user:
        with pytest.raises(psycopg.errors.InvalidAuthorizationSpecification):
            with wrong_user.transaction():
                wrong_user.execute("SELECT app.accept_invitation(%s)", (ids["invite_hash"],))

    with _api(tenant_db, ids["invitee"], None) as conn:
        joined_org = conn.execute(
            "SELECT app.accept_invitation(%s) AS org_id", (ids["invite_hash"],)
        ).fetchone()["org_id"]
        assert joined_org == ids["org_a"]
        conn.execute(
            "SELECT set_config('app.org_id', %s, true)", (str(ids["org_a"]),)
        )
        assert conn.execute("SELECT app.role() AS role").fetchone()["role"] == "agent"
        with pytest.raises(psycopg.errors.InvalidAuthorizationSpecification):
            with conn.transaction():
                conn.execute("SELECT app.accept_invitation(%s)", (ids["invite_hash"],))


def test_app_api_cannot_call_privileged_bootstrap_functions_as_browser_roles(tenant_db):
    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        assert admin.execute(
            "SELECT has_function_privilege('app_api', 'app.create_organization(text,text)', 'EXECUTE') AS allowed"
        ).fetchone()["allowed"] is True
        assert admin.execute(
            "SELECT has_function_privilege('authenticated', 'app.create_organization(text,text)', 'EXECUTE') AS allowed"
        ).fetchone()["allowed"] is False
        assert admin.execute(
            "SELECT has_function_privilege('anon', 'app.accept_invitation(text)', 'EXECUTE') AS allowed"
        ).fetchone()["allowed"] is False


def test_bounded_pool_disables_prepared_statements_and_resets_tenant_context(tenant_db):
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        with pool.transaction(ids["requester"], ids["org_a"]) as conn:
            assert conn.prepare_threshold is None
            assert conn.execute("SELECT app.role() AS role").fetchone()["role"] == "requester"
            assert _count(conn, "tickets") == 1
        # max_size=1 forces the next tenant to reuse the same physical connection.
        with pool.transaction(ids["owner_b"], ids["org_b"]) as conn:
            assert conn.execute("SELECT app.role() AS role").fetchone()["role"] == "owner"
            assert _count(conn, "tickets") == 1
        with pool.transaction(ids["requester"], ids["org_a"]) as conn:
            assert conn.execute("SELECT app.role() AS role").fetchone()["role"] == "requester"
            assert _count(conn, "tickets") == 1



@pytest.mark.m3_services
def test_m3_ticket_create_is_idempotent_and_writes_audit_and_outbox(tenant_db):
    from src.m3_services import TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        service = TicketService(pool)
        first = service.create(
            ids["requester"], ids["org_a"],
            title="New VPN issue", description="VPN disconnects",
            priority="high", idempotency_key="m3-create-once",
        )
        replay = service.create(
            ids["requester"], ids["org_a"],
            title="New VPN issue", description="VPN disconnects",
            priority="high", idempotency_key="m3-create-once",
        )
        assert first == replay
        assert first["number"] == 2
        updated = service.update(
            ids["agent"], ids["org_a"], first["number"],
            expected_version=1, status="in_progress",
        )
        comment = service.add_comment(
            ids["agent"], ids["org_a"], first["number"],
            body="We are investigating.", internal=False,
            idempotency_key="m3-create-comment-outbox",
        )
        assert updated["status"] == "in_progress"

    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        assert admin.execute(
            """SELECT count(*) AS n FROM public.tickets
               WHERE org_id = %s AND title = 'New VPN issue'""",
            (ids["org_a"],),
        ).fetchone()["n"] == 1
        assert admin.execute(
            """SELECT count(*) AS n FROM public.audit_events
               WHERE org_id = %s AND action = 'ticket.created'
                 AND target_id = %s""",
            (ids["org_a"], first["id"]),
        ).fetchone()["n"] == 1
        payloads = {
            row["template"]: row["payload"]
            for row in admin.execute(
                """SELECT template, payload FROM public.email_outbox
                   WHERE org_id = %s AND (
                     payload->>'ticket_id' = %s OR payload->>'ticket_number' = %s
                   ) ORDER BY created_at""",
                (ids["org_a"], first["id"], str(first["number"])),
            ).fetchall()
        }
        assert payloads["ticket_created"] == {
            "ticket_number": first["number"], "ticket_id": first["id"],
        }
        assert payloads["ticket_updated"] == {
            "ticket_number": first["number"], "status": "in_progress",
        }
        assert payloads["ticket_comment"] == {
            "ticket_number": first["number"], "comment_id": comment["id"],
        }


@pytest.mark.m3_services
def test_m3_ticket_and_idempotency_roll_back_when_outbox_insert_fails(tenant_db):
    from src.m3_services import TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    title = "Outbox failure atomicity"
    key = "m3-outbox-rollback"
    request_id = "m3-outbox-rollback-request"
    with psycopg.connect(tenant_db["admin_url"]) as admin:
        admin.execute(
            """CREATE OR REPLACE FUNCTION public.awd_test_fail_email_outbox()
               RETURNS trigger LANGUAGE plpgsql AS $$
               BEGIN RAISE EXCEPTION 'intentional outbox test failure'; END $$"""
        )
        admin.execute(
            """CREATE TRIGGER awd_test_fail_email_outbox
               BEFORE INSERT ON public.email_outbox
               FOR EACH ROW EXECUTE FUNCTION public.awd_test_fail_email_outbox()"""
        )
    try:
        with TenantConnectionPool(
            tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
        ) as pool:
            with pytest.raises(psycopg.Error):
                TicketService(pool).create(
                    ids["requester"], ids["org_a"], title=title,
                    description="The outbox insert must abort the whole transaction.",
                    idempotency_key=key, request_id=request_id,
                )
    finally:
        with psycopg.connect(tenant_db["admin_url"]) as admin:
            admin.execute("DROP TRIGGER IF EXISTS awd_test_fail_email_outbox ON public.email_outbox")
            admin.execute("DROP FUNCTION IF EXISTS public.awd_test_fail_email_outbox()")

    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        assert admin.execute(
            "SELECT count(*) AS n FROM public.tickets WHERE org_id = %s AND title = %s",
            (ids["org_a"], title),
        ).fetchone()["n"] == 0
        assert admin.execute(
            "SELECT count(*) AS n FROM public.idempotency_keys WHERE org_id = %s AND user_id = %s AND key = %s",
            (ids["org_a"], ids["requester"], key),
        ).fetchone()["n"] == 0
        assert admin.execute(
            "SELECT count(*) AS n FROM public.audit_events WHERE org_id = %s AND request_id = %s",
            (ids["org_a"], request_id),
        ).fetchone()["n"] == 0


@pytest.mark.m3_services
def test_m3_idempotency_key_cannot_be_reused_with_a_different_body(tenant_db):
    from src.m3_services import ServiceError, TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        service = TicketService(pool)
        service.create(
            ids["requester"], ids["org_a"],
            title="First payload", description="Original",
            idempotency_key="m3-conflict-key",
        )
        with pytest.raises(ServiceError) as error:
            service.create(
                ids["requester"], ids["org_a"],
                title="Different payload", description="Changed",
                idempotency_key="m3-conflict-key",
            )
        assert error.value.status == 409


@pytest.mark.m3_services
def test_m3_ticket_state_machine_and_stale_version_conflict(tenant_db):
    from src.m3_services import ServiceError, TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        service = TicketService(pool)
        ticket = service.create(
            ids["requester"], ids["org_a"],
            title="State machine issue", description="Test lifecycle",
            idempotency_key="m3-state-machine",
        )
        opened = service.update(
            ids["agent"], ids["org_a"], ticket["number"],
            expected_version=1, status="in_progress",
        )
        resolved = service.update(
            ids["agent"], ids["org_a"], ticket["number"],
            expected_version=2, status="resolved",
        )
        reopened = service.update(
            ids["requester"], ids["org_a"], ticket["number"],
            expected_version=3, status="in_progress",
        )
        assert opened["status"] == "in_progress"
        assert resolved["status"] == "resolved"
        assert reopened["status"] == "in_progress"
        assert reopened["version"] == 4
        with pytest.raises(ServiceError) as error:
            service.update(
                ids["agent"], ids["org_a"], ticket["number"],
                expected_version=3, status="open",
            )
        assert error.value.status == 409


@pytest.mark.m3_services
def test_m3_requester_cannot_assign_or_change_priority(tenant_db):
    from src.m3_services import ServiceError, TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        service = TicketService(pool)
        with pytest.raises(ServiceError) as error:
            service.update(
                ids["requester"], ids["org_a"], 1,
                expected_version=1, priority="high",
            )
        assert error.value.status == 403


@pytest.mark.m3_services
def test_m3_persistent_quota_is_atomic_and_enforced(tenant_db):
    ids = tenant_db["ids"]
    quota_user = _create_test_member(tenant_db, ids["org_a"])
    with _api(tenant_db, quota_user, ids["org_a"]) as conn:
        conn.execute(
            "SELECT app.consume_quota('user_minute', %s, 1, 60)",
            (quota_user,),
        )
        with pytest.raises(psycopg.Error) as error:
            with conn.transaction():
                conn.execute(
                    "SELECT app.consume_quota('user_minute', %s, 1, 60)",
                    (quota_user,),
                )
        assert error.value.sqlstate == "54000"



@pytest.mark.m3_services
def test_m3_concurrent_same_idempotency_key_creates_exactly_one_ticket(tenant_db):
    from concurrent.futures import ThreadPoolExecutor
    from src.m3_services import TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=4, timeout=10, sslmode="disable"
    ) as pool:
        service = TicketService(pool)

        def create_once(_):
            return service.create(
                ids["requester"], ids["org_a"],
                title="Concurrent retry", description="One logical request",
                idempotency_key="m3-concurrent-once",
            )

        with ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(create_once, range(4)))
        assert len({item["id"] for item in results}) == 1
        assert len({item["number"] for item in results}) == 1

    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        assert admin.execute(
            """SELECT count(*) AS n FROM public.tickets
               WHERE org_id = %s AND title = 'Concurrent retry'""",
            (ids["org_a"],),
        ).fetchone()["n"] == 1


@pytest.mark.m3_services
def test_m3_nonmember_receives_non_disclosing_not_found(tenant_db):
    from src.m3_services import ServiceError, TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        with pytest.raises(ServiceError) as error:
            TicketService(pool).get(ids["owner_b"], ids["org_a"], 1)
        assert error.value.status == 404
        assert error.value.code == "not_found"


@pytest.mark.m3_services
def test_m3_chat_quota_reserves_user_and_organization_buckets(tenant_db):
    from src.m3_services import TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    quota_user = _create_test_member(tenant_db, ids["org_a"])
    before = _quota_snapshot(tenant_db, ids["org_a"], quota_user)
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        service = TicketService(pool)
        service.consume_chat_quota(quota_user, ids["org_a"])
        service.consume_chat_quota(quota_user, ids["org_a"])

    after = _quota_snapshot(tenant_db, ids["org_a"], quota_user)
    assert {
        scope: after.get(scope, 0) - before.get(scope, 0)
        for scope in ("user_minute", "user_day", "org_day")
    } == {"user_minute": 2, "user_day": 2, "org_day": 2}


@pytest.mark.m3_services
def test_m3_chat_quota_rolls_back_earlier_buckets_when_daily_bucket_is_full(tenant_db):
    from src.m3_services import ServiceError, TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    quota_user = _create_test_member(tenant_db, ids["org_a"])
    before = _quota_snapshot(tenant_db, ids["org_a"], quota_user)
    with psycopg.connect(tenant_db["admin_url"]) as admin:
        admin.execute(
            """INSERT INTO public.quota_counters
               (org_id, scope, subject_id, window_start, requests)
               VALUES (%s, 'user_day', %s,
                       to_timestamp(floor(extract(epoch FROM now()) / 86400) * 86400), 100)""",
            (ids["org_a"], quota_user),
        )

    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        with pytest.raises(ServiceError) as error:
            TicketService(pool).consume_chat_quota(quota_user, ids["org_a"])
    assert error.value.status == 429

    after = _quota_snapshot(tenant_db, ids["org_a"], quota_user)
    assert after.get("user_minute", 0) == before.get("user_minute", 0)
    assert after.get("user_day", 0) == 100
    assert after.get("org_day", 0) == before.get("org_day", 0)


@pytest.mark.m3_services
def test_m3_chat_quota_concurrent_reservations_stop_at_user_minute_limit(tenant_db):
    from src.m3_services import ServiceError, TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    quota_user = _create_test_member(tenant_db, ids["org_a"])
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=10, timeout=5, sslmode="disable"
    ) as pool:
        service = TicketService(pool)

        def reserve():
            try:
                service.consume_chat_quota(quota_user, ids["org_a"])
                return "accepted"
            except ServiceError as error:
                assert error.status == 429
                return "limited"

        with ThreadPoolExecutor(max_workers=10) as executor:
            outcomes = list(executor.map(lambda _: reserve(), range(12)))
    assert outcomes.count("accepted") == 10
    assert outcomes.count("limited") == 2



@pytest.mark.m3_services
def test_m3_denied_ticket_lookup_commits_non_disclosing_audit(tenant_db):
    from src.m3_services import ServiceError, TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=2, timeout=5, sslmode="disable"
    ) as pool:
        service = TicketService(pool)
        private = service.create(
            ids["agent"], ids["org_a"],
            title="Agent private ticket", description="Not visible to requester",
            idempotency_key="m3-private-ticket",
        )
        with pytest.raises(ServiceError) as error:
            service.get(ids["requester"], ids["org_a"], private["number"])
        assert error.value.status == 404

    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        event = admin.execute(
            """SELECT outcome, action, target_id FROM public.audit_events
               WHERE org_id = %s AND action = 'ticket.read' AND target_id = %s
               ORDER BY created_at DESC LIMIT 1""",
            (ids["org_a"], str(private["number"])),
        ).fetchone()
        assert event == {
            "outcome": "denied",
            "action": "ticket.read",
            "target_id": str(private["number"]),
        }



@pytest.mark.m3_services
def test_m3_agent_can_assign_ticket_and_change_priority(tenant_db):
    from src.m3_services import TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        service = TicketService(pool)
        ticket = service.create(
            ids["requester"], ids["org_a"],
            title="Assignment test", description="Agent should assign this",
            idempotency_key="m3-assignment",
        )
        updated = service.update(
            ids["agent"], ids["org_a"], ticket["number"],
            expected_version=1, priority="high", assignee_id=ids["admin"],
        )
        assert updated["priority"] == "high"
        assert updated["assignee_id"] == str(ids["admin"])
        assert updated["version"] == 2


@pytest.mark.m3_services
def test_m3_requester_can_close_own_open_ticket(tenant_db):
    from src.m3_services import TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        closed = TicketService(pool).update(
            ids["requester"], ids["org_a"], 1,
            expected_version=1, status="closed",
        )
        assert closed["status"] == "closed"
        assert closed["version"] == 2


@pytest.mark.m3_services
def test_m3_requester_cannot_create_internal_comment(tenant_db):
    from src.m3_services import ServiceError, TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        with pytest.raises(ServiceError) as error:
            TicketService(pool).add_comment(
                ids["requester"], ids["org_a"], 1,
                body="Private internal note", internal=True,
                idempotency_key="m3-requester-internal",
            )
        assert error.value.status == 403



@pytest.mark.m3_services
def test_m3_workspace_create_is_idempotent_and_uses_owner_quota(tenant_db):
    from src.m3_services import WorkspaceService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        service = WorkspaceService(pool)
        first = service.create(
            ids["new_org_user"], name="Second workspace",
            slug=f"m3-second-{uuid.uuid4().hex[:8]}",
            idempotency_key="m3-workspace-create",
        )
        replay = service.create(
            ids["new_org_user"], name="Second workspace",
            slug=first["slug"], idempotency_key="m3-workspace-create",
        )
        assert first == replay
        assert first["role"] == "owner"

    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        assert admin.execute(
            """SELECT count(*) AS n FROM public.memberships
               WHERE user_id = %s AND role = 'owner' AND status = 'active'""",
            (ids["new_org_user"],),
        ).fetchone()["n"] == 2
        assert admin.execute(
            """SELECT count(*) AS n FROM public.audit_events
               WHERE org_id = %s AND action = 'organization.created'""",
            (UUID(first["org_id"]),),
        ).fetchone()["n"] == 1


@pytest.mark.m3_services
def test_m3_invitation_create_and_accept_are_email_bound_and_idempotent(tenant_db):
    from src.m3_services import InvitationService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=2, timeout=5, sslmode="disable"
    ) as pool:
        service = InvitationService(pool)
        invite = service.create(
            ids["admin"], ids["org_a"], email=tenant_db["users"]["owner_b"],
            role="agent", idempotency_key="m3-invite-owner-b",
        )
        with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
            outbox = admin.execute(
                """SELECT payload FROM public.email_outbox
                   WHERE org_id = %s AND template = 'invitation'
                     AND payload->>'invitation_id' = %s
                   ORDER BY created_at DESC LIMIT 1""",
                (ids["org_a"], invite["id"]),
            ).fetchone()
        assert outbox["payload"]["invitation_id"] == invite["id"]
        assert outbox["payload"]["role"] == "agent"
        token = outbox["payload"]["token"]
        assert isinstance(token, str) and len(token) >= 40
        accepted = service.accept(
            ids["owner_b"], token=token, idempotency_key="m3-accept-owner-b",
        )
        replay = service.accept(
            ids["owner_b"], token=token, idempotency_key="m3-accept-owner-b",
        )
        assert accepted == replay
        assert accepted == {"org_id": str(ids["org_a"]), "status": "accepted"}

    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        membership = admin.execute(
            """SELECT role, status FROM public.memberships
               WHERE org_id = %s AND user_id = %s""",
            (ids["org_a"], ids["owner_b"]),
        ).fetchone()
        assert membership == {"role": "agent", "status": "active"}
        outbox_state = admin.execute(
            """SELECT cancelled_at FROM public.email_outbox
               WHERE org_id = %s AND template = 'invitation'
                 AND payload->>'invitation_id' = %s""",
            (ids["org_a"], invite["id"]),
        ).fetchone()
        assert outbox_state["cancelled_at"] is not None
        assert admin.execute(
            """SELECT count(*) AS n FROM public.audit_events
               WHERE org_id = %s AND actor_id = %s AND action = 'membership.joined'""",
            (ids["org_a"], ids["owner_b"]),
        ).fetchone()["n"] == 1


@pytest.mark.m3_services
def test_m3_conversation_create_message_and_read_are_idempotent(tenant_db):
    from src.m3_services import ConversationService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=2, timeout=5, sslmode="disable"
    ) as pool:
        service = ConversationService(pool)
        conversation = service.create(
            ids["requester"], ids["org_a"], title="VPN help",
            idempotency_key="m3-conversation-create",
        )
        message = service.add_user_message(
            ids["requester"], ids["org_a"], UUID(conversation["id"]),
            content="My VPN disconnects", idempotency_key="m3-conversation-message",
        )
        replay = service.add_user_message(
            ids["requester"], ids["org_a"], UUID(conversation["id"]),
            content="My VPN disconnects", idempotency_key="m3-conversation-message",
        )
        detail = service.get(ids["requester"], ids["org_a"], UUID(conversation["id"]))
        assert message == replay
        assert detail["messages"][0]["content"] == "My VPN disconnects"


@pytest.mark.m3_services
def test_m3_update_missing_ticket_commits_denied_audit(tenant_db):
    from src.m3_services import ServiceError, TicketService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    missing_number = 987654
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        with pytest.raises(ServiceError) as error:
            TicketService(pool).update(
                ids["requester"], ids["org_a"], missing_number,
                expected_version=1, status="closed",
            )
    assert error.value.status == 404
    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        event = admin.execute(
            """SELECT action, target_id, outcome FROM public.audit_events
               WHERE org_id = %s AND actor_id = %s AND action = 'ticket.update'
                 AND target_id = %s ORDER BY created_at DESC LIMIT 1""",
            (ids["org_a"], ids["requester"], str(missing_number)),
        ).fetchone()
    assert event == {"action": "ticket.update", "target_id": str(missing_number), "outcome": "denied"}


@pytest.mark.m3_services
def test_m3_admin_cannot_change_or_remove_an_owner(tenant_db):
    from src.m3_services import OrganizationAdminService, ServiceError
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        service = OrganizationAdminService(pool)
        with pytest.raises(ServiceError) as update_error:
            service.update_member(
                ids["admin"], ids["org_a"], ids["owner_a"], role="agent",
            )
        assert update_error.value.status == 403
        with pytest.raises(ServiceError) as remove_error:
            service.remove_member(ids["admin"], ids["org_a"], ids["owner_a"])
        assert remove_error.value.status == 403
        for unknown_member in (uuid.uuid4(), ids["foreign_member"]):
            with pytest.raises(ServiceError) as missing_error:
                service.update_member(
                    ids["admin"], ids["org_a"], unknown_member, role="requester",
                )
            assert missing_error.value.status == 404


@pytest.mark.m3_services
def test_m3_owner_can_transfer_ownership_without_leaving_org_ownerless(tenant_db):
    from src.m3_services import OrganizationAdminService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        OrganizationAdminService(pool).transfer_owner(
            ids["owner_a"], ids["org_a"], ids["admin"],
        )
    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        roles = admin.execute(
            """SELECT user_id, role FROM public.memberships
               WHERE org_id = %s AND user_id = ANY(%s)""",
            (ids["org_a"], [ids["owner_a"], ids["admin"]]),
        ).fetchall()
        by_user = {row["user_id"]: row["role"] for row in roles}
        assert by_user[ids["owner_a"]] == "admin"
        assert by_user[ids["admin"]] == "owner"


@pytest.mark.m3_services
def test_m3_invitation_can_be_revoked_by_admin(tenant_db):
    from src.m3_services import InvitationService, OrganizationAdminService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        invite = InvitationService(pool).create(
            ids["admin"], ids["org_a"], email="revoke-me@example.test",
            role="requester", idempotency_key="m3-revoke-invite-create",
        )
        OrganizationAdminService(pool).revoke_invitation(
            ids["admin"], ids["org_a"], UUID(invite["id"]),
        )
        with pytest.raises(Exception):
            InvitationService(pool).accept(
                ids["owner_b"], token="x" * 32, idempotency_key="m3-revoke-accept",
            )
    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        outbox_state = admin.execute(
            """SELECT cancelled_at FROM public.email_outbox
               WHERE org_id = %s AND template = 'invitation'
                 AND payload->>'invitation_id' = %s""",
            (ids["org_a"], invite["id"]),
        ).fetchone()
        assert outbox_state["cancelled_at"] is not None


@pytest.mark.m3_services
def test_m3_admin_can_read_audit_and_usage_with_json_safe_dates(tenant_db):
    from src.m3_services import OrganizationAdminService
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=1, timeout=5, sslmode="disable"
    ) as pool:
        service = OrganizationAdminService(pool)
        audit = service.list_audit(ids["admin"], ids["org_a"], limit=20)
        usage = service.usage(ids["admin"], ids["org_a"], days=30)
        assert audit
        assert usage
        assert isinstance(usage[0]["day"], str)



@pytest.mark.m3_services
def test_m3_global_daily_token_budget_reservations_are_atomic(tenant_db):
    from src.m3_services import GlobalTokenBudgetService, ServiceError
    from src.tenant_db import TenantConnectionPool

    ids = tenant_db["ids"]
    with TenantConnectionPool(
        tenant_db["app_url"], min_size=1, max_size=2, timeout=5, sslmode="disable"
    ) as pool:
        service = GlobalTokenBudgetService(pool)
        reservation = service.reserve(
            ids["requester"], ids["org_a"], daily_budget=100, reserved_tokens=80,
        )
        with pytest.raises(ServiceError) as error:
            service.reserve(
                ids["agent"], ids["org_a"], daily_budget=100, reserved_tokens=80,
            )
        assert error.value.status == 429
        service.settle(
            ids["requester"], ids["org_a"], reservation, actual_tokens=60,
        )

    with psycopg.connect(tenant_db["admin_url"], row_factory=dict_row) as admin:
        usage = admin.execute(
            """SELECT reserved_tokens, actual_tokens
               FROM public.platform_daily_usage WHERE day = current_date"""
        ).fetchone()
        assert usage == {"reserved_tokens": 0, "actual_tokens": 60}
