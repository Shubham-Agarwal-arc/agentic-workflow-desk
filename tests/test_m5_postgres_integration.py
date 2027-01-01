"""Disposable local PostgreSQL acceptance for M5 KB lifecycle and RLS."""
from __future__ import annotations

import os
import secrets
import uuid
from urllib.parse import urlparse

import pytest

psycopg = pytest.importorskip("psycopg")
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from src.m3_services import ServiceError
from src.m5_knowledge import KnowledgeBaseService, retrieve_hybrid_for_org
from src.tenant_db import TenantConnectionPool


class FixedEmbedder:
    def __init__(self):
        self.calls = 0

    @staticmethod
    def _vector():
        return [1.0] + [0.0] * 383

    def embed_documents(self, texts):
        self.calls += 1
        return [self._vector() for _ in texts]

    def embed_query(self, text):
        return self._vector()


def _database_url() -> str:
    value = os.getenv("AWD_TEST_DATABASE_URL", "").strip()
    if not value:
        pytest.skip("AWD_TEST_DATABASE_URL is required for M5 PostgreSQL acceptance")
    if urlparse(value).hostname not in {"localhost", "127.0.0.1", "::1"}:
        pytest.fail("M5 tests refuse to connect to a non-loopback database")
    return value


def test_m5_tenant_lifecycle_versions_citations_and_hybrid_retrieval():
    admin_url = _database_url()
    suffix = uuid.uuid4().hex[:12]
    org_a, org_b = uuid.uuid4(), uuid.uuid4()
    admin_a, requester_a, admin_b = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    doc_a, doc_b = uuid.uuid4(), uuid.uuid4()
    password = secrets.token_urlsafe(32)

    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(sql.SQL("ALTER ROLE app_api PASSWORD {}").format(sql.Literal(password)))
    app_url = make_conninfo(admin_url, user="app_api", password=password)
    pool = TenantConnectionPool(app_url, min_size=1, max_size=4, sslmode="disable")
    embedder = FixedEmbedder()
    service = KnowledgeBaseService(pool, embedder)

    try:
        with psycopg.connect(admin_url, row_factory=dict_row) as admin:
            for user_id, email in (
                (admin_a, f"m5-admin-a-{suffix}@example.test"),
                (requester_a, f"m5-requester-a-{suffix}@example.test"),
                (admin_b, f"m5-admin-b-{suffix}@example.test"),
            ):
                admin.execute(
                    """INSERT INTO auth.users
                       (id, aud, role, email, email_confirmed_at, created_at, updated_at)
                       VALUES (%s, 'authenticated', 'authenticated', %s, now(), now(), now())""",
                    (user_id, email),
                )
            admin.execute(
                """INSERT INTO public.organizations(id, name, slug)
                   VALUES (%s, 'M5 Alpha', %s), (%s, 'M5 Beta', %s)""",
                (org_a, f"m5-alpha-{suffix}", org_b, f"m5-beta-{suffix}"),
            )
            admin.cursor().executemany(
                """INSERT INTO public.memberships(org_id, user_id, role, status)
                   VALUES (%s, %s, %s, 'active')""",
                [
                    (org_a, admin_a, "admin"),
                    (org_a, requester_a, "requester"),
                    (org_b, admin_b, "admin"),
                ],
            )

        created_a = service.create_document(
            admin_a, org_a, title="vpn.md",
            content="# VPN setup\n\nUse the managed VPN client and MFA.",
            idempotency_key=f"m5-create-a-{suffix}",
        )
        assert created_a["status"] == "draft"
        assert created_a["chunk_count"] >= 1
        replayed = service.create_document(
            admin_a, org_a, title="vpn.md",
            content="# VPN setup\\n\\nUse the managed VPN client and MFA.",
            idempotency_key=f"m5-create-a-{suffix}",
        )
        assert replayed["id"] == created_a["id"]
        service.publish(admin_a, org_a, doc_id(created_a), 1)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with pool.transaction(admin_a, org_a) as conn:
                conn.execute(
                    """UPDATE public.kb_document_versions SET title = 'tampered'
                       WHERE org_id = %s AND document_id = %s AND version = 1""",
                    (org_a, doc_id(created_a)),
                )

        created_b = service.create_document(
            admin_b, org_b, title="payroll.md",
            content="# Payroll\n\nPayroll policy is private to this organization.",
            idempotency_key=f"m5-create-b-{suffix}",
        )
        service.publish(admin_b, org_b, doc_id(created_b), 1)

        details = service.get_document(requester_a, org_a, doc_id(created_a))
        assert [item["version"] for item in details["versions"]] == [1]

        draft = service.update_document(
            admin_a, org_a, doc_id(created_a), title="vpn.md",
            content="# VPN setup\n\nUse the managed VPN client. Contact IT for MFA reset.",
            idempotency_key=f"m5-update-a-{suffix}",
        )
        assert draft["version"] == 2
        draft_preview = service.preview(admin_a, org_a, doc_id(created_a), 2)
        assert "Contact IT" in " ".join(draft_preview["passages"])

        with psycopg.connect(admin_url, row_factory=dict_row) as admin:
            draft_chunk = admin.execute(
                """SELECT id FROM public.kb_chunks
                   WHERE org_id = %s AND document_id = %s AND version = 2
                   ORDER BY ordinal LIMIT 1""",
                (org_a, doc_id(created_a)),
            ).fetchone()["id"]

        with pytest.raises(ServiceError) as hidden_draft:
            service.get_citation(requester_a, org_a, draft_chunk)
        assert hidden_draft.value.status == 404

        requester_versions_before_publish = service.get_document(
            requester_a, org_a, doc_id(created_a)
        )["versions"]
        assert [item["version"] for item in requester_versions_before_publish] == [1]

        service.publish(admin_a, org_a, doc_id(created_a), 2)
        published_v2 = service.get_document(requester_a, org_a, doc_id(created_a))
        assert [item["version"] for item in published_v2["versions"]] == [2]
        assert service.get_citation(requester_a, org_a, draft_chunk)["version"] == 2

        rollback = service.rollback(
            admin_a, org_a, doc_id(created_a), 1,
            idempotency_key=f"m5-rollback-a-{suffix}",
        )
        assert rollback["version"] == 3
        rollback_replay = service.rollback(
            admin_a, org_a, doc_id(created_a), 1,
            idempotency_key=f"m5-rollback-a-{suffix}",
        )
        assert rollback_replay["version"] == 3
        rolled_back = service.get_document(requester_a, org_a, doc_id(created_a))
        assert [item["version"] for item in rolled_back["versions"]] == [3]
        with psycopg.connect(admin_url, row_factory=dict_row) as admin:
            rollback_chunk = admin.execute(
                """SELECT id FROM public.kb_chunks
                   WHERE org_id = %s AND document_id = %s AND version = 3
                   ORDER BY ordinal LIMIT 1""",
                (org_a, doc_id(created_a)),
            ).fetchone()["id"]
        assert service.get_citation(requester_a, org_a, rollback_chunk)["version"] == 3

        with pytest.raises(ServiceError) as cross_org:
            service.get_document(requester_a, org_b, doc_id(created_b))
        assert cross_org.value.status == 404

        alpha_hits = retrieve_hybrid_for_org(
            pool, requester_a, org_a, "VPN managed client", embedder.embed_query("VPN managed client")
        )
        assert alpha_hits
        assert {item.metadata["title"] for item in alpha_hits} == {"vpn.md"}
        service.archive(admin_a, org_a, doc_id(created_a))
        archived_hits = retrieve_hybrid_for_org(
            pool, requester_a, org_a, "VPN managed client", embedder.embed_query("VPN managed client")
        )
        assert archived_hits == []
        with pytest.raises(ServiceError) as requester_write:
            service.create_document(
                requester_a, org_a, title="forbidden.md", content="No.",
                idempotency_key=f"m5-forbidden-{suffix}",
            )
        assert requester_write.value.status == 403

    finally:
        pool.close()
        try:
            with psycopg.connect(admin_url, row_factory=dict_row) as admin:
                admin.execute("DELETE FROM public.organizations WHERE id IN (%s, %s)", (org_a, org_b))
                admin.execute(
                    "DELETE FROM auth.users WHERE id IN (%s, %s, %s)",
                    (admin_a, requester_a, admin_b),
                )
        except Exception:
            # Preserve the original assertion/SQL failure; this is a disposable
            # local database and the next workflow run starts with db reset.
            pass


def doc_id(result):
    return uuid.UUID(str(result["id"]))
