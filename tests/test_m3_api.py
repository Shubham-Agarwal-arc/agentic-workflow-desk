"""M3 API contract and authorization unit tests; no external services required."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.m3_api import (
    CommentCreate, ConversationCreate, InvitationAccept, InvitationCreate,
    MemberPatch, MessageCreate, OwnerTransfer, TicketCreate, TicketPatch,
    WorkspaceCreate, _error,
)
from src.m3_services import ServiceError, _canonical_hash, _require_role


def test_ticket_create_is_strict_and_normalizes_text():
    value = TicketCreate.model_validate({
        "title": "  VPN access  ",
        "description": "  Cannot connect  ",
        "priority": "high",
    })
    assert value.title == "VPN access"
    assert value.description == "Cannot connect"


def test_ticket_create_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        TicketCreate.model_validate({
            "title": "VPN",
            "description": "Issue",
            "owner_id": "attacker-controlled",
        })


@pytest.mark.parametrize("priority", ["urgent", "HIGH", "", "low "])
def test_ticket_create_rejects_invalid_priority(priority):
    with pytest.raises(ValidationError):
        TicketCreate.model_validate({
            "title": "VPN",
            "description": "Issue",
            "priority": priority,
        })


def test_comment_rejects_blank_body():
    with pytest.raises(ValidationError):
        CommentCreate.model_validate({"body": "  "})


def test_patch_requires_positive_version_and_rejects_extra_fields():
    with pytest.raises(ValidationError):
        TicketPatch.model_validate({"expected_version": 0})
    with pytest.raises(ValidationError):
        TicketPatch.model_validate({"expected_version": 1, "requester_id": "spoofed"})


def test_role_hierarchy_is_enforced():
    _require_role("owner", "admin")
    _require_role("admin", "agent")
    with pytest.raises(ServiceError) as error:
        _require_role("requester", "agent")
    assert error.value.status == 403


def test_idempotency_hash_is_order_independent():
    assert _canonical_hash({"title": "VPN", "priority": "high"}) == _canonical_hash(
        {"priority": "high", "title": "VPN"}
    )


def test_error_envelope_contains_request_id():
    response = _error(ServiceError("not_found", "Ticket not found.", 404), "req-123")
    assert response.status_code == 404
    assert response.body == (
        b'{"error":{"code":"not_found","message":"Ticket not found.","request_id":"req-123"}}'
    )



def test_workspace_create_model_rejects_unknown_fields_and_normalizes_slug():
    value = WorkspaceCreate.model_validate_json(
        b'{"name":"  Support Team  ","slug":"SUPPORT-TEAM"}'
    )
    assert value.name == "Support Team"
    assert value.slug == "support-team"
    with pytest.raises(ValidationError):
        WorkspaceCreate.model_validate({"name": "Support", "slug": "support", "owner_id": "spoof"})


def test_invitation_models_require_bounded_token_and_reject_extra_fields():
    invite = InvitationCreate.model_validate_json(
        b'{"email":"agent@example.test","role":"agent"}'
    )
    assert invite.email == "agent@example.test"
    assert invite.role == "agent"
    accepted = InvitationAccept.model_validate_json(
        b'{"token":"0123456789abcdefghijklmnop"}'
    )
    assert len(accepted.token) >= 20
    with pytest.raises(ValidationError):
        InvitationAccept.model_validate({"token": "short", "org_id": "spoofed"})


def test_conversation_and_member_models_are_strict():
    conversation = ConversationCreate.model_validate_json(b'{"title":"IT Support"}')
    message = MessageCreate.model_validate_json(b'{"content":"VPN keeps disconnecting"}')
    member = MemberPatch.model_validate_json(b'{"role":"agent","status":"active"}')
    assert conversation.title == "IT Support"
    assert message.content == "VPN keeps disconnecting"
    assert member.role == "agent"
    with pytest.raises(ValidationError):
        MemberPatch.model_validate({"role": "owner", "unexpected": True})


def test_owner_transfer_model_parses_uuid_and_rejects_extra_fields():
    member_id = "11111111-1111-4111-8111-111111111111"
    transfer = OwnerTransfer.model_validate_json(
        ('{"new_owner_id":"' + member_id + '"}').encode()
    )
    assert str(transfer.new_owner_id) == member_id
    with pytest.raises(ValidationError):
        OwnerTransfer.model_validate({"new_owner_id": member_id, "actor_id": "spoofed"})


def _route_test_client():
    pytest.importorskip("httpx")
    from starlette.applications import Starlette
    from starlette.routing import Route
    from starlette.testclient import TestClient
    from src import m3_api
    app = Starlette(routes=[
        Route("/v1/orgs", m3_api.create_workspace, methods=["POST"]),
        Route("/v1/orgs/{org_id:uuid}/tickets", m3_api.list_tickets, methods=["GET"]),
    ])
    return TestClient(app)


def test_m3_workspace_route_requires_bearer_and_preserves_request_id():
    client = _route_test_client()
    response = client.post(
        "/v1/orgs", json={"name": "Support", "slug": "support"},
        headers={"X-Request-ID": "route-missing-bearer"},
    )
    assert response.status_code == 401
    assert response.json() == {
        "error": {
            "code": "unauthorized",
            "message": "Valid bearer credentials are required.",
            "request_id": "route-missing-bearer",
        }
    }


def test_m3_workspace_route_uses_verified_subject_and_rejects_forged_owner(monkeypatch):
    from uuid import UUID
    from src import m3_api

    client = _route_test_client()
    actor_id = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    captured = {}

    class StubWorkspaceService:
        def create(self, user_id, *, name, slug, idempotency_key):
            captured.update({
                "user_id": user_id, "name": name, "slug": slug,
                "idempotency_key": idempotency_key,
            })
            return {"org_id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
                    "name": name, "slug": slug, "role": "owner"}

    monkeypatch.setattr(m3_api, "_verified_subject", lambda request: actor_id)
    monkeypatch.setattr(m3_api, "workspaces", lambda: StubWorkspaceService())
    forged = client.post(
        "/v1/orgs",
        json={"name": "Support", "slug": "support", "owner_id": "attacker"},
        headers={"Idempotency-Key": "route-forged-owner"},
    )
    assert forged.status_code == 422
    assert captured == {}

    response = client.post(
        "/v1/orgs", json={"name": "  Support Team  ", "slug": "SUPPORT-TEAM"},
        headers={"Idempotency-Key": "route-workspace-create"},
    )
    assert response.status_code == 201
    assert captured == {
        "user_id": actor_id, "name": "Support Team", "slug": "support-team",
        "idempotency_key": "route-workspace-create",
    }


def test_m3_ticket_route_normalizes_starlette_uuid_converter_and_bounds_pagination(monkeypatch):
    from uuid import UUID
    from src import m3_api

    client = _route_test_client()
    actor_id = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    org_id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    seen = {}

    class StubTicketService:
        def list(self, user_id, supplied_org_id, *, cursor, limit, queue):
            seen.update({"user": user_id, "org": supplied_org_id, "cursor": cursor,
                         "limit": limit, "queue": queue})
            return [{"number": 7}, {"number": 6}, {"number": 5}]

    monkeypatch.setattr(m3_api, "_verified_subject", lambda request: actor_id)
    monkeypatch.setattr(m3_api, "services", lambda: StubTicketService())
    response = client.get(f"/v1/orgs/{org_id}/tickets?limit=2")
    assert response.status_code == 200
    assert response.json() == {
        "items": [{"number": 7}, {"number": 6}],
        "next_cursor": 6,
    }
    assert seen["org"] == UUID(org_id)
    assert seen["user"] == actor_id
    assert seen["limit"] == 2

    for query in ("limit=0", "limit=101", "limit=bad", "cursor=0", "cursor=-1", "cursor=bad", "queue=maybe"):
        invalid = client.get(f"/v1/orgs/{org_id}/tickets?{query}")
        assert invalid.status_code == 422
        assert invalid.json()["error"]["code"] == "validation_error"
        assert invalid.json()["error"]["request_id"]


def test_m3_jwks_verification_checks_signature_issuer_audience_and_subject(monkeypatch):
    jwt = pytest.importorskip("jwt")
    rsa = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.rsa")
    from types import SimpleNamespace
    from uuid import UUID
    from starlette.requests import Request
    from src import m3_api
    import time

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    now = int(time.time())

    class StubJWKS:
        def get_signing_key_from_jwt(self, token):
            return SimpleNamespace(key=private_key.public_key())

    monkeypatch.setattr(m3_api, "_jwks_client", lambda url: StubJWKS())
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_JWT_MODE", "jwks")
    monkeypatch.setenv("SUPABASE_JWKS_URL", "https://example.supabase.co/auth/v1/.well-known/jwks.json")

    def request_for(token):
        return Request({
            "type": "http", "method": "GET", "path": "/v1/me",
            "headers": [(b"authorization", f"Bearer {token}".encode())],
            "query_string": b"", "scheme": "https",
            "server": ("example.test", 443), "client": ("127.0.0.1", 12345),
            "http_version": "1.1",
        })

    claims = {
        "sub": str(subject), "iss": "https://example.supabase.co/auth/v1",
        "aud": "authenticated", "iat": now, "exp": now + 300,
        "email": "test@example.test",
    }
    token = jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "test-key"})
    assert m3_api._verified_subject(request_for(token)) == subject

    bad_issuer = jwt.encode(
        dict(claims, iss="https://attacker.example/auth/v1"),
        private_key, algorithm="RS256", headers={"kid": "test-key"},
    )
    bad_signature = jwt.encode(
        claims, other_key, algorithm="RS256", headers={"kid": "test-key"},
    )
    for invalid in (bad_issuer, bad_signature):
        with pytest.raises(ServiceError) as error:
            m3_api._verified_subject(request_for(invalid))
        assert error.value.status == 401


@pytest.mark.parametrize(
    ("role", "cursor", "expected_predicate"),
    [
        ("agent", None, "WHERE org_id = %s"),
        ("agent", 17, "WHERE org_id = %s AND number < %s"),
        ("requester", None, "WHERE org_id = %s AND requester_id = %s"),
        ("requester", 17, "WHERE org_id = %s AND requester_id = %s AND number < %s"),
    ],
)
def test_ticket_list_uses_sargable_first_and_next_page_queries(role, cursor, expected_predicate):
    from contextlib import nullcontext
    from uuid import UUID
    from src.m3_services import TicketService

    class Cursor:
        def __init__(self, row=None):
            self.row = row

        def fetchone(self):
            return self.row

        def fetchall(self):
            return []

    class Connection:
        def __init__(self):
            self.statements = []

        def execute(self, query, params=()):
            normalized = " ".join(query.split())
            self.statements.append((normalized, params))
            if "FROM public.memberships" in normalized:
                return Cursor({"role": role})
            return Cursor()

    class Pool:
        def __init__(self):
            self.connection = Connection()

        def transaction(self, user_id, org_id):
            return nullcontext(self.connection)

    pool = Pool()
    actor = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
    organization = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
    TicketService(pool).list(actor, organization, cursor=cursor, limit=50)
    query, params = pool.connection.statements[-1]
    assert expected_predicate in query
    assert "ORDER BY number DESC LIMIT %s" in query
    assert "IS NULL OR" not in query
    assert " = false OR " not in query
    assert params[-1] == 51
