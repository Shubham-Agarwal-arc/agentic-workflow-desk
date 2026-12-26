"""Optional Firestore-backed ticket repository.

Enable with TICKET_STORAGE_BACKEND=firestore and Application Default
Credentials. The default remains SQLite for local development.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from src.db import MAX_ISSUE_LENGTH, MAX_USER_LENGTH, VALID_PRIORITIES, _validated_text


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class FirestoreTicketRepository:
    """Firestore implementation with numeric IDs compatible with the MCP API.

    Ticket IDs are allocated transactionally from a single counter document.
    This is suitable for a small pilot, not a high-throughput ticketing system:
    the counter is a serialization point and should later be replaced by
    opaque IDs or a sharded allocation strategy.
    """

    def __init__(self, client: Any, *, collection: str = "helpdesk_tickets"):
        self.client = client
        self._tickets = client.collection(collection)
        self._audit = client.collection(f"{collection}_audit")
        self._counter = client.collection("_system").document(f"{collection}_counter")

    @classmethod
    def from_environment(cls) -> "FirestoreTicketRepository":
        try:
            from google.cloud import firestore
        except ImportError as error:
            raise RuntimeError(
                "Firestore storage requires google-cloud-firestore. "
                "Install it with: pip install 'google-cloud-firestore>=2.16,<3'"
            ) from error
        project = os.getenv("GOOGLE_CLOUD_PROJECT") or None
        return cls(firestore.Client(project=project))

    @staticmethod
    def _ticket(data: dict | None) -> dict | None:
        if data is None:
            return None
        return {
            "id": int(data["id"]),
            "user": data["user"],
            "issue": data["issue"],
            "priority": data["priority"],
            "status": data["status"],
            "created_at": data["created_at"],
        }

    def create_ticket(self, user: str, issue: str, priority: str = "medium") -> dict:
        user = _validated_text(user, "user", MAX_USER_LENGTH)
        issue = _validated_text(issue, "issue", MAX_ISSUE_LENGTH)
        if not isinstance(priority, str) or priority not in VALID_PRIORITIES:
            raise ValueError("priority must be low, medium, or high")

        from google.cloud import firestore

        transaction = self.client.transaction()
        counter_ref = self._counter
        ticket_collection = self._tickets
        audit_collection = self._audit
        created_at = _now()

        @firestore.transactional
        def allocate_and_write(txn):
            counter = next(iter(txn.get(counter_ref)))
            counter_data = counter.to_dict() or {}
            current = counter_data.get("value", 0) if counter.exists else 0
            ticket_id = int(current) + 1
            ticket = {
                "id": ticket_id,
                "user": user,
                "issue": issue,
                "priority": priority,
                "status": "open",
                "created_at": created_at,
            }
            txn.set(counter_ref, {"value": ticket_id})
            txn.set(ticket_collection.document(str(ticket_id)), ticket)
            txn.set(audit_collection.document(), {
                "action": "created", "subject": user,
                "ticket_id": ticket_id, "created_at": created_at,
            })
            return ticket

        return allocate_and_write(transaction)

    def get_ticket(self, ticket_id: int) -> dict | None:
        self._validate_id(ticket_id)
        snapshot = self._tickets.document(str(ticket_id)).get()
        self._write_audit("read_requested", str(ticket_id), ticket_id)
        return self._ticket(snapshot.to_dict() if snapshot.exists else None)

    def get_ticket_for_user(self, ticket_id: int, user: str) -> dict | None:
        self._validate_id(ticket_id)
        user = _validated_text(user, "user", MAX_USER_LENGTH)
        snapshot = self._tickets.document(str(ticket_id)).get()
        data = snapshot.to_dict() if snapshot.exists else None
        self._write_audit("read_requested", user, ticket_id)
        if data is None or data.get("user") != user:
            return None
        return self._ticket(data)

    def list_tickets(self, user: str) -> list[dict]:
        user = _validated_text(user, "user", MAX_USER_LENGTH)
        snapshots = (
            self._tickets.where("user", "==", user)
            .order_by("id", direction="DESCENDING")
            .stream()
        )
        self._write_audit("listed", user, None)
        return [self._ticket(snapshot.to_dict()) for snapshot in snapshots]

    def list_audit_events(self) -> list[dict]:
        snapshots = self._audit.order_by("created_at").stream()
        events = []
        for snapshot in snapshots:
            data = snapshot.to_dict()
            events.append({
                "id": snapshot.id,
                "action": data["action"],
                "subject": data["subject"],
                "ticket_id": data.get("ticket_id"),
                "created_at": data["created_at"],
            })
        return events

    def _write_audit(self, action: str, subject: str, ticket_id: int | None):
        self._audit.add({
            "action": action,
            "subject": subject,
            "ticket_id": ticket_id,
            "created_at": _now(),
        })

    @staticmethod
    def _validate_id(ticket_id: int):
        if isinstance(ticket_id, bool) or not isinstance(ticket_id, int) or ticket_id < 1:
            raise ValueError("ticket_id must be a positive integer")
