"""M3 API contract and authorization unit tests; no external services required."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.m3_api import CommentCreate, TicketCreate, TicketPatch, _error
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
