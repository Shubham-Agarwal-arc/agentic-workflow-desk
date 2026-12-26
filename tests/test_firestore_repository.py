"""Fast, credential-free contract checks for the optional Firestore adapter."""
import pytest

from src.firestore_repository import FirestoreTicketRepository


class _Collection:
    def document(self, *_args):
        return self


class _Client:
    def collection(self, *_args):
        return _Collection()


def test_firestore_ticket_mapping_preserves_mcp_shape():
    assert FirestoreTicketRepository._ticket({
        "id": 7,
        "user": "alice",
        "issue": "VPN unavailable",
        "priority": "high",
        "status": "open",
        "created_at": "2026-12-26T10:00:00+00:00",
        "ignored_internal_field": "not exposed",
    }) == {
        "id": 7,
        "user": "alice",
        "issue": "VPN unavailable",
        "priority": "high",
        "status": "open",
        "created_at": "2026-12-26T10:00:00+00:00",
    }


@pytest.mark.parametrize("ticket_id", [0, -1, True, "7", None])
def test_firestore_rejects_invalid_ticket_ids(ticket_id):
    with pytest.raises(ValueError, match="positive integer"):
        FirestoreTicketRepository._validate_id(ticket_id)


def test_firestore_validates_ticket_input_before_network_access():
    repository = FirestoreTicketRepository(_Client())
    with pytest.raises(ValueError, match="priority"):
        repository.create_ticket("alice", "VPN unavailable", "urgent")
    with pytest.raises(ValueError, match="must not be empty"):
        repository.create_ticket("alice", "   ")
