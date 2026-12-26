"""Live Firestore Emulator contract tests (never target a production project).

Run with FIRESTORE_EMULATOR_HOST set by the firebase-tools emulator.
"""
import os
import uuid

import pytest

firestore = pytest.importorskip("google.cloud.firestore")
from google.auth.credentials import AnonymousCredentials

from src.firestore_repository import FirestoreTicketRepository


pytestmark = pytest.mark.firestore_integration


@pytest.fixture
def repository():
    if not os.getenv("FIRESTORE_EMULATOR_HOST"):
        pytest.skip("Firestore Emulator is not running")
    collection = f"awd_test_{uuid.uuid4().hex}"
    client = firestore.Client(
        project="demo-agentic-workflow-desk",
        credentials=AnonymousCredentials(),
    )
    repo = FirestoreTicketRepository(client, collection=collection)
    yield repo
    for name in (collection, f"{collection}_audit"):
        for snapshot in client.collection(name).stream():
            snapshot.reference.delete()
    client.collection("_system").document(f"{collection}_counter").delete()


def test_firestore_ticket_lifecycle_and_owner_isolation(repository):
    first = repository.create_ticket("alice", "VPN unavailable", "high")
    second = repository.create_ticket("alice", "Email unavailable")
    repository.create_ticket("bob", "Private payroll issue")

    assert first["id"] == 1
    assert second["id"] == 2
    assert repository.get_ticket(first["id"])["issue"] == "VPN unavailable"
    assert repository.get_ticket_for_user(first["id"], "alice") == first
    assert repository.get_ticket_for_user(first["id"], "bob") is None
    assert [item["id"] for item in repository.list_tickets("alice")] == [2, 1]
    assert repository.list_tickets("unknown") == []


def test_firestore_creation_and_audit_are_written(repository):
    ticket = repository.create_ticket("alice", "Laptop cannot boot")
    events = repository.list_audit_events()
    assert len(events) == 1
    assert events[0]["action"] == "created"
    assert events[0]["subject"] == "alice"
    assert events[0]["ticket_id"] == ticket["id"]
