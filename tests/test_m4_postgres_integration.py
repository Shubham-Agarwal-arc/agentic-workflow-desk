"""Disposable local PostgreSQL acceptance for M4 confirmation-gated actions."""
from __future__ import annotations

import os
import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import pytest

psycopg = pytest.importorskip("psycopg")
from psycopg.conninfo import make_conninfo
from psycopg import sql
from psycopg.rows import dict_row

from src.m3_services import ServiceError
from src.m4_agent import PendingTicketActionService
from src.tenant_db import TenantConnectionPool


pytestmark = pytest.mark.integration


def _database_url() -> str:
    value = os.getenv("AWD_TEST_DATABASE_URL", "").strip()
    if not value:
        pytest.skip("AWD_TEST_DATABASE_URL is required for M4 PostgreSQL acceptance")
    if urlparse(value).hostname not in {"localhost", "127.0.0.1", "::1"}:
        pytest.fail("M4 tests refuse to connect to a non-loopback database")
    return value


def test_m4_pending_ticket_actions_are_tenant_scoped_atomic_and_single_use():
    admin_url = _database_url()
    suffix = uuid.uuid4().hex[:12]
    org_a, org_b = uuid.uuid4(), uuid.uuid4()
    user_a, user_b = uuid.uuid4(), uuid.uuid4()
    conversation_a, conversation_b = uuid.uuid4(), uuid.uuid4()
    password = secrets.token_urlsafe(32)

    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(sql.SQL("ALTER ROLE app_api PASSWORD {}").format(sql.Literal(password)))
    app_url = make_conninfo(admin_url, user="app_api", password=password)
    pool = TenantConnectionPool(app_url, min_size=1, max_size=4, sslmode="disable")
    service = PendingTicketActionService(pool)

    try:
        with psycopg.connect(admin_url, row_factory=dict_row) as admin:
            for user_id, email in (
                (user_a, f"m4-user-a-{suffix}@example.test"),
                (user_b, f"m4-user-b-{suffix}@example.test"),
            ):
                admin.execute(
                    """INSERT INTO auth.users
                       (id, aud, role, email, email_confirmed_at, created_at, updated_at)
                       VALUES (%s, 'authenticated', 'authenticated', %s, now(), now(), now())""",
                    (user_id, email),
                )
            admin.execute(
                """INSERT INTO public.organizations(id, name, slug)
                   VALUES (%s, 'M4 Alpha', %s), (%s, 'M4 Beta', %s)""",
                (org_a, f"m4-alpha-{suffix}", org_b, f"m4-beta-{suffix}"),
            )
            admin.cursor().executemany(
                """INSERT INTO public.memberships(org_id, user_id, role, status)
                   VALUES (%s, %s, 'requester', 'active')""",
                [(org_a, user_a), (org_b, user_b)],
            )
            admin.cursor().executemany(
                """INSERT INTO public.conversations(id, org_id, user_id, title)
                   VALUES (%s, %s, %s, 'M4 acceptance')""",
                [(conversation_a, org_a, user_a), (conversation_b, org_b, user_b)],
            )

        action = service.create(
            user_a, org_a, conversation_a,
            title="VPN access", description="VPN disconnects repeatedly", priority="high",
        )
        assert action["id"]
        assert service.list_open(user_a, org_a, conversation_a)[0]["id"] == action["id"]

        with psycopg.connect(admin_url, row_factory=dict_row) as admin:
            assert admin.execute(
                "SELECT count(*) AS n FROM public.pending_actions WHERE id = %s",
                (uuid.UUID(action["id"]),),
            ).fetchone()["n"] == 1
            assert admin.execute(
                "SELECT count(*) AS n FROM public.tickets WHERE org_id = %s",
                (org_a,),
            ).fetchone()["n"] == 0

        # A second tenant cannot confirm another user's action, even when it
        # knows the UUID. The response is intentionally non-disclosing.
        with pytest.raises(ServiceError) as cross_tenant:
            service.confirm(user_b, org_b, action["id"])
        assert cross_tenant.value.status == 409

        # Two simultaneous confirmations must produce exactly one ticket.
        def confirm_once():
            try:
                return ("success", service.confirm(user_a, org_a, action["id"]))
            except ServiceError as error:
                return ("error", error.status)

        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes = list(executor.map(lambda _: confirm_once(), range(2)))
        assert sum(item[0] == "success" for item in outcomes) == 1
        assert sum(item[0] == "error" and item[1] == 409 for item in outcomes) == 1
        ticket = next(item[1] for item in outcomes if item[0] == "success")
        assert ticket["number"] >= 1
        assert ticket["title"] == "VPN access"
        assert ticket["description"] == "VPN disconnects repeatedly"
        assert ticket["priority"] == "high"
        assert ticket["status"] == "open"

        with psycopg.connect(admin_url, row_factory=dict_row) as admin:
            assert admin.execute(
                "SELECT count(*) AS n FROM public.tickets WHERE org_id = %s",
                (org_a,),
            ).fetchone()["n"] == 1
            assert admin.execute(
                "SELECT consumed_at IS NOT NULL AS consumed FROM public.pending_actions WHERE id = %s",
                (uuid.UUID(action["id"]),),
            ).fetchone()["consumed"] is True
            assert admin.execute(
                """SELECT count(*) AS n FROM public.audit_events
                   WHERE org_id = %s AND action = 'ticket.created' AND target_id = %s""",
                (org_a, ticket["id"]),
            ).fetchone()["n"] == 1
            assert admin.execute(
                """SELECT count(*) AS n FROM public.email_outbox
                   WHERE org_id = %s AND template = 'ticket_created'
                     AND payload->>'ticket_id' = %s""",
                (org_a, ticket["id"]),
            ).fetchone()["n"] == 1

        with pytest.raises(ServiceError) as replay:
            service.confirm(user_a, org_a, action["id"])
        assert replay.value.status == 409

        expired = service.create(
            user_a, org_a, conversation_a,
            title="Expired draft", description="This should never become a ticket.",
        )
        with psycopg.connect(admin_url) as admin:
            admin.execute(
                "UPDATE public.pending_actions SET created_at = now() - interval '2 minutes', expires_at = now() - interval '1 second' WHERE id = %s",
                (uuid.UUID(expired["id"]),),
            )
        with pytest.raises(ServiceError) as expired_error:
            service.confirm(user_a, org_a, expired["id"])
        assert expired_error.value.status == 409

        with psycopg.connect(admin_url, row_factory=dict_row) as admin:
            for privilege in ("INSERT", "UPDATE", "DELETE"):
                assert admin.execute(
                    "SELECT has_table_privilege('app_api', 'public.pending_actions', %s) AS allowed",
                    (privilege,),
                ).fetchone()["allowed"] is False
            for function_name in (
                "app.create_pending_ticket(uuid,jsonb)",
                "app.list_open_pending_ticket_actions(uuid)",
                "app.confirm_pending_ticket(uuid)",
            ):
                assert admin.execute(
                    "SELECT has_function_privilege('app_api', %s, 'EXECUTE') AS allowed",
                    (function_name,),
                ).fetchone()["allowed"] is True
                assert admin.execute(
                    "SELECT has_function_privilege('authenticated', %s, 'EXECUTE') AS allowed",
                    (function_name,),
                ).fetchone()["allowed"] is False

    finally:
        pool.close()
        try:
            with psycopg.connect(admin_url) as admin:
                admin.execute(
                    "DELETE FROM public.organizations WHERE id IN (%s, %s)",
                    (org_a, org_b),
                )
                admin.execute(
                    "DELETE FROM auth.users WHERE id IN (%s, %s)",
                    (user_a, user_b),
                )
        except Exception:
            pass
