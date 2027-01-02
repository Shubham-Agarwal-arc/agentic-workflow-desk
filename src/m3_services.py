"""M3 transactional ticket services.

HTTP handlers must pass only identity and organization values established by
verified authentication and membership checks. All writes run inside the
tenant-scoped transaction supplied by TenantConnectionPool.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from src.tenant_db import TenantConnectionPool


class ServiceError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


ROLE_ORDER = {"requester": 0, "agent": 1, "admin": 2, "owner": 3}
PRIORITIES = {"low", "medium", "high"}
STATUSES = {"open", "in_progress", "resolved", "closed"}


def _canonical_hash(value: dict[str, Any]) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _json(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        key: value.isoformat() if isinstance(value, (datetime, date))
        else str(value) if isinstance(value, UUID)
        else value
        for key, value in row.items()
    }


def _audit(conn, org_id: UUID, actor_id: UUID, action: str, target_type: str,
           target_id: str | None, request_id: str | None, outcome: str = "success") -> None:
    conn.execute(
        """INSERT INTO public.audit_events
           (org_id, actor_id, action, target_type, target_id, outcome, request_id)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (org_id, actor_id, action, target_type, target_id, outcome, request_id),
    )



def _enqueue_email(conn, org_id: UUID, to_user_id: UUID | None, to_email: str,
                   template: str, payload: dict[str, Any]) -> None:
    """Insert an outbox event with an explicitly typed JSONB payload."""
    conn.execute(
        """INSERT INTO public.email_outbox
           (org_id, to_user_id, to_email, template, payload)
           VALUES (%s, %s, %s, %s, %s::jsonb)""",
        (org_id, to_user_id, to_email, template,
         json.dumps(payload, separators=(",", ":"), ensure_ascii=False)),
    )

def _membership(conn, user_id: UUID, org_id: UUID) -> str:
    row = conn.execute(
        """SELECT role FROM public.memberships
           WHERE org_id = %s AND user_id = %s AND status = 'active'""",
        (org_id, user_id),
    ).fetchone()
    if row is None:
        raise ServiceError("not_found", "Organization not found.", 404)
    return row["role"]


def _require_role(role: str, minimum: str) -> None:
    if ROLE_ORDER[role] < ROLE_ORDER[minimum]:
        raise ServiceError("forbidden", "You do not have permission to perform this action.", 403)


def _idempotency_begin(conn, org_id: UUID, user_id: UUID, key: str,
                       request: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    if not isinstance(key, str) or not key.strip() or len(key) > 200:
        raise ServiceError("idempotency_key_required", "A valid Idempotency-Key header is required.", 400)
    digest = _canonical_hash(request)
    conn.execute(
        """DELETE FROM public.idempotency_keys
           WHERE org_id = %s AND user_id = %s AND key = %s AND expires_at <= now()""",
        (org_id, user_id, key),
    )
    conn.execute(
        """INSERT INTO public.idempotency_keys
           (org_id, user_id, key, request_hash, response, expires_at)
           VALUES (%s, %s, %s, %s, '{}'::jsonb, now() + interval '24 hours')
           ON CONFLICT (org_id, user_id, key) DO NOTHING""",
        (org_id, user_id, key, digest),
    )
    row = conn.execute(
        """SELECT request_hash, response FROM public.idempotency_keys
           WHERE org_id = %s AND user_id = %s AND key = %s FOR UPDATE""",
        (org_id, user_id, key),
    ).fetchone()
    if row is None:
        raise ServiceError("idempotency_conflict", "The request could not be reserved; retry it.", 409)
    if row["request_hash"] != digest:
        raise ServiceError("idempotency_conflict", "This Idempotency-Key was already used for a different request.", 409)
    response = row["response"]
    return digest, response if isinstance(response, dict) and response else None


def _idempotency_finish(conn, org_id: UUID, user_id: UUID, key: str,
                        digest: str, response: dict[str, Any]) -> None:
    conn.execute(
        """UPDATE public.idempotency_keys SET response = %s::jsonb
           WHERE org_id = %s AND user_id = %s AND key = %s AND request_hash = %s""",
        (json.dumps(response, separators=(",", ":")), org_id, user_id, key, digest),
    )


class TicketService:
    def __init__(self, pool: TenantConnectionPool):
        self.pool = pool

    def consume_chat_quota(self, user_id: UUID, org_id: UUID) -> None:
        """Atomically reserve the configured persistent chat request buckets."""
        with self.pool.transaction(user_id, org_id) as conn:
            _membership(conn, user_id, org_id)
            try:
                conn.execute(
                    "SELECT app.consume_quota('user_minute', %s, 10, 60)",
                    (user_id,),
                )
                conn.execute(
                    "SELECT app.consume_quota('user_day', %s, 100, 86400)",
                    (user_id,),
                )
                conn.execute(
                    "SELECT app.consume_quota('org_day', %s, 1000, 86400)",
                    (org_id,),
                )
            except Exception as error:
                if getattr(error, "sqlstate", None) == "54000":
                    raise ServiceError("quota_exceeded", "Chat request quota exceeded.", 429) from error
                raise

    def create(self, user_id: UUID, org_id: UUID, *, title: str, description: str,
               priority: str = "medium", idempotency_key: str,
               request_id: str | None = None) -> dict[str, Any]:
        title = title.strip() if isinstance(title, str) else ""
        description = description.strip() if isinstance(description, str) else ""
        if not 1 <= len(title) <= 200:
            raise ServiceError("validation_error", "title must be 1 to 200 characters.")
        if not 1 <= len(description) <= 20000:
            raise ServiceError("validation_error", "description must be 1 to 20000 characters.")
        if priority not in PRIORITIES:
            raise ServiceError("validation_error", "priority must be low, medium, or high.")
        request = {"title": title, "description": description, "priority": priority}
        with self.pool.transaction(user_id, org_id) as conn:
            _membership(conn, user_id, org_id)
            digest, replay = _idempotency_begin(conn, org_id, user_id, idempotency_key, request)
            if replay is not None:
                return replay
            try:
                conn.execute(
                    "SELECT app.consume_quota('ticket_user_day', %s, 20, 86400)",
                    (user_id,),
                )
            except Exception as error:
                if getattr(error, "sqlstate", None) == "54000":
                    raise ServiceError("quota_exceeded", "Daily ticket limit reached.", 429) from error
                raise
            number = conn.execute("SELECT app.next_ticket_number() AS number").fetchone()["number"]
            row = conn.execute(
                """INSERT INTO public.tickets
                   (org_id, number, requester_id, title, description, priority)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   RETURNING id, number, title, description, priority, status, version, created_at, updated_at""",
                (org_id, number, user_id, title, description, priority),
            ).fetchone()
            result = _json(row)
            _audit(conn, org_id, user_id, "ticket.created", "ticket", str(row["id"]), request_id)
            # Resolve the requester's confirmed email from auth.users inside
            # the same transaction; the outbox worker sends asynchronously.
            email = conn.execute("SELECT app.email_for_user(%s) AS email", (user_id,)).fetchone()
            if email and email["email"]:
                _enqueue_email(
                    conn, org_id, user_id, email["email"], "ticket_created",
                    {"ticket_number": number, "ticket_id": str(row["id"])},
                )
            _idempotency_finish(conn, org_id, user_id, idempotency_key, digest, result)
            return result

    def get(self, user_id: UUID, org_id: UUID, number: int) -> dict[str, Any]:
        denied = False
        result = None
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            row = conn.execute(
                """SELECT id, number, requester_id, assignee_id, title, description,
                          priority, status, version, created_at, updated_at,
                          resolved_at, closed_at
                   FROM public.tickets WHERE org_id = %s AND number = %s""",
                (org_id, number),
            ).fetchone()
            if row is None or (role == "requester" and row["requester_id"] != user_id):
                _audit(conn, org_id, user_id, "ticket.read", "ticket", str(number), None, "denied")
                denied = True
            else:
                comments = conn.execute(
                    """SELECT id, author_id, body, internal, created_at
                       FROM public.ticket_comments
                       WHERE org_id = %s AND ticket_id = %s
                       ORDER BY created_at DESC, id DESC LIMIT 101""",
                    (org_id, row["id"]),
                ).fetchall()
                _audit(conn, org_id, user_id, "ticket.read", "ticket", str(row["id"]), None)
                result = _json(row)
                result["comments_truncated"] = len(comments) > 100
                result["comments"] = [_json(comment) for comment in reversed(comments[:100])]
        # Exit normally so the denied lookup audit is committed before the
        # non-disclosing 404 is returned to the caller.
        if denied:
            raise ServiceError("not_found", "Ticket not found.", 404)
        return result

    def list(self, user_id: UUID, org_id: UUID, *, cursor: int | None = None,
             limit: int = 50, queue: bool = False) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ServiceError("validation_error", "limit must be between 1 and 100.")
        if cursor is not None and (
            isinstance(cursor, bool) or not isinstance(cursor, int) or cursor < 1
        ):
            raise ServiceError("validation_error", "cursor must be a positive ticket number.")
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            if queue:
                _require_role(role, "agent")
            # Keep first-page and keyset-page predicates separate. Nullable-cursor
            # OR predicates make it harder for PostgreSQL to choose the narrow
            # (org_id, number) index range under concurrent tenant traffic.
            if role == "requester":
                if cursor is None:
                    rows = conn.execute(
                        """SELECT id, number, title, priority, status, version, created_at, updated_at
                           FROM public.tickets
                           WHERE org_id = %s AND requester_id = %s
                           ORDER BY number DESC LIMIT %s""",
                        (org_id, user_id, limit + 1),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """SELECT id, number, title, priority, status, version, created_at, updated_at
                           FROM public.tickets
                           WHERE org_id = %s AND requester_id = %s AND number < %s
                           ORDER BY number DESC LIMIT %s""",
                        (org_id, user_id, cursor, limit + 1),
                    ).fetchall()
            elif cursor is None:
                rows = conn.execute(
                    """SELECT id, number, title, priority, status, version, created_at, updated_at
                       FROM public.tickets
                       WHERE org_id = %s
                       ORDER BY number DESC LIMIT %s""",
                    (org_id, limit + 1),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT id, number, title, priority, status, version, created_at, updated_at
                       FROM public.tickets
                       WHERE org_id = %s AND number < %s
                       ORDER BY number DESC LIMIT %s""",
                    (org_id, cursor, limit + 1),
                ).fetchall()
            return [_json(row) for row in rows]

    def update(self, user_id: UUID, org_id: UUID, number: int, *,
               expected_version: int, status: str | None = None,
               priority: str | None = None, assignee_id: UUID | None = None,
               request_id: str | None = None) -> dict[str, Any]:
        if status is not None and status not in STATUSES:
            raise ServiceError("validation_error", "Invalid ticket status.")
        if priority is not None and priority not in PRIORITIES:
            raise ServiceError("validation_error", "Invalid ticket priority.")
        if isinstance(expected_version, bool) or not isinstance(expected_version, int) or expected_version < 1:
            raise ServiceError("validation_error", "expected_version must be a positive integer.")
        if status is None and priority is None and assignee_id is None:
            raise ServiceError("validation_error", "At least one ticket field must change.")
        missing = False
        result = None
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            row = conn.execute(
                "SELECT * FROM public.tickets WHERE org_id = %s AND number = %s FOR UPDATE",
                (org_id, number),
            ).fetchone()
            if row is None:
                _audit(conn, org_id, user_id, "ticket.update", "ticket", str(number), request_id, "denied")
                missing = True
            else:
                is_staff = role in {"agent", "admin", "owner"}
                if not is_staff:
                    if row["requester_id"] != user_id or priority is not None or assignee_id is not None:
                        raise ServiceError("forbidden", "You do not have permission to update this ticket.", 403)
                    allowed = (row["status"] == "open" and status == "closed") or (
                        row["status"] == "resolved" and status == "in_progress"
                        and row["resolved_at"] is not None
                        and row["resolved_at"] >= datetime.now(timezone.utc) - timedelta(days=14)
                    )
                    if not allowed:
                        raise ServiceError("invalid_transition", "Requesters may close an open ticket or reopen a resolved ticket within 14 days.", 409)
                else:
                    transitions = {
                        "open": {"in_progress", "closed"},
                        "in_progress": {"open", "resolved"},
                        "resolved": {"in_progress", "closed"},
                        "closed": set(),
                    }
                    if status is not None and status != row["status"] and status not in transitions[row["status"]]:
                        raise ServiceError("invalid_transition", "This ticket status transition is not allowed.", 409)
                    if assignee_id is not None:
                        # Membership SELECT RLS intentionally exposes only the
                        # caller's own row to non-admin roles. Use the narrowly
                        # scoped SECURITY DEFINER predicate so agents can validate
                        # staff assignees without broadening membership visibility.
                        assignee = conn.execute(
                            "SELECT app.is_active_staff_member(%s) AS active",
                            (assignee_id,),
                        ).fetchone()
                        if assignee is None or not assignee["active"]:
                            raise ServiceError("invalid_assignee", "Assignee must be an active agent or administrator.", 422)
                if row["version"] != expected_version:
                    raise ServiceError("version_conflict", "Ticket was changed by someone else. Refresh and retry.", 409)
                next_status = status if status is not None else row["status"]
                resolved_at = "now()" if next_status == "resolved" and row["status"] != "resolved" else "resolved_at"
                closed_at = "now()" if next_status == "closed" and row["status"] != "closed" else "closed_at"
                updated = conn.execute(
                    f"""UPDATE public.tickets SET
                           status = %s, priority = %s,
                           assignee_id = CASE WHEN %s THEN %s ELSE assignee_id END,
                           version = version + 1, updated_at = now(),
                           resolved_at = {resolved_at}, closed_at = {closed_at}
                         WHERE org_id = %s AND number = %s AND version = %s
                         RETURNING id, number, title, description, priority, status,
                                   version, requester_id, assignee_id, created_at, updated_at,
                                   resolved_at, closed_at""",
                    (next_status, priority or row["priority"], assignee_id is not None,
                     assignee_id, org_id, number, expected_version),
                ).fetchone()
                if updated is None:
                    raise ServiceError("version_conflict", "Ticket was changed by someone else. Refresh and retry.", 409)
                _audit(conn, org_id, user_id, "ticket.updated", "ticket", str(row["id"]), request_id)
                if next_status != row["status"]:
                    recipient = updated["requester_id"]
                    email = conn.execute("SELECT app.email_for_user(%s) AS email", (recipient,)).fetchone()
                    if email and email["email"]:
                        _enqueue_email(
                            conn, org_id, recipient, email["email"], "ticket_updated",
                            {"ticket_number": number, "status": next_status},
                        )
                result = _json(updated)
        if missing:
            raise ServiceError("not_found", "Ticket not found.", 404)
        return result


    def add_comment(self, user_id: UUID, org_id: UUID, number: int, *,
                    body: str, internal: bool = False, idempotency_key: str,
                    request_id: str | None = None) -> dict[str, Any]:
        body = body.strip() if isinstance(body, str) else ""
        if not 1 <= len(body) <= 10000 or not isinstance(internal, bool):
            raise ServiceError("validation_error", "Invalid comment.")
        request = {"number": number, "body": body, "internal": internal}
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            if internal:
                _require_role(role, "agent")
            digest, replay = _idempotency_begin(conn, org_id, user_id, idempotency_key, request)
            if replay is not None:
                return replay
            ticket = conn.execute(
                """SELECT id, requester_id FROM public.tickets
                   WHERE org_id = %s AND number = %s""",
                (org_id, number),
            ).fetchone()
            if ticket is None or (role == "requester" and ticket["requester_id"] != user_id):
                raise ServiceError("not_found", "Ticket not found.", 404)
            row = conn.execute(
                """INSERT INTO public.ticket_comments
                   (org_id, ticket_id, author_id, body, internal)
                   VALUES (%s, %s, %s, %s, %s)
                   RETURNING id, ticket_id, author_id, body, internal, created_at""",
                (org_id, ticket["id"], user_id, body, internal),
            ).fetchone()
            result = _json(row)
            _audit(conn, org_id, user_id, "ticket.comment.created", "ticket", str(ticket["id"]), request_id)
            if role in {"agent", "admin", "owner"} and not internal:
                email = conn.execute(
                    "SELECT app.email_for_user(%s) AS email", (ticket["requester_id"],)
                ).fetchone()
                if email and email["email"]:
                    _enqueue_email(
                        conn, org_id, ticket["requester_id"], email["email"], "ticket_comment",
                        {"ticket_number": number, "comment_id": str(row["id"])},
                    )
            _idempotency_finish(conn, org_id, user_id, idempotency_key, digest, result)
            return result


def _user_idempotency_begin(conn, user_id: UUID, key: str,
                            request: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    if not isinstance(key, str) or not key.strip() or len(key) > 200:
        raise ServiceError("idempotency_key_required", "A valid Idempotency-Key header is required.", 400)
    digest = _canonical_hash(request)
    conn.execute(
        """DELETE FROM public.user_idempotency_keys
           WHERE user_id = %s AND key = %s AND expires_at <= now()""",
        (user_id, key),
    )
    conn.execute(
        """INSERT INTO public.user_idempotency_keys
           (user_id, key, request_hash, response, expires_at)
           VALUES (%s, %s, %s, '{}'::jsonb, now() + interval '24 hours')
           ON CONFLICT (user_id, key) DO NOTHING""",
        (user_id, key, digest),
    )
    row = conn.execute(
        """SELECT request_hash, response FROM public.user_idempotency_keys
           WHERE user_id = %s AND key = %s FOR UPDATE""",
        (user_id, key),
    ).fetchone()
    if row is None or row["request_hash"] != digest:
        raise ServiceError("idempotency_conflict", "This Idempotency-Key was already used for a different request.", 409)
    response = row["response"]
    return digest, response if isinstance(response, dict) and response else None


def _user_idempotency_finish(conn, user_id: UUID, key: str,
                             digest: str, response: dict[str, Any]) -> None:
    conn.execute(
        """UPDATE public.user_idempotency_keys SET response = %s::jsonb
           WHERE user_id = %s AND key = %s AND request_hash = %s""",
        (json.dumps(response, separators=(",", ":")), user_id, key, digest),
    )


class WorkspaceService:
    def __init__(self, pool: TenantConnectionPool):
        self.pool = pool

    def create(self, user_id: UUID, *, name: str, slug: str,
               idempotency_key: str) -> dict[str, Any]:
        name = name.strip() if isinstance(name, str) else ""
        slug = slug.strip().lower() if isinstance(slug, str) else ""
        if not 1 <= len(name) <= 120:
            raise ServiceError("validation_error", "Workspace name must be 1 to 120 characters.")
        if not 2 <= len(slug) <= 63 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            raise ServiceError("validation_error", "Workspace slug is invalid.")
        request = {"name": name, "slug": slug}
        with self.pool.transaction(user_id, None) as conn:
            digest, replay = _user_idempotency_begin(conn, user_id, idempotency_key, request)
            if replay is not None:
                return replay
            try:
                org_id = conn.execute(
                    "SELECT app.create_organization(%s, %s) AS org_id",
                    (name, slug),
                ).fetchone()["org_id"]
            except Exception as error:
                if getattr(error, "sqlstate", None) == "54000":
                    raise ServiceError("quota_exceeded", "Workspace creation limit reached.", 429) from error
                if getattr(error, "sqlstate", None) == "23505":
                    raise ServiceError("slug_unavailable", "That workspace slug is already in use.", 409) from error
                raise
            result = {"org_id": str(org_id), "name": name, "slug": slug, "role": "owner"}
            _user_idempotency_finish(conn, user_id, idempotency_key, digest, result)
            return result


class InvitationService:
    def __init__(self, pool: TenantConnectionPool):
        self.pool = pool

    def create(self, user_id: UUID, org_id: UUID, *, email: str, role: str,
               idempotency_key: str, request_id: str | None = None) -> dict[str, Any]:
        import secrets
        email = email.strip().lower() if isinstance(email, str) else ""
        if not 3 <= len(email) <= 320 or "@" not in email:
            raise ServiceError("validation_error", "A valid invitation email is required.")
        if role not in {"requester", "agent", "admin"}:
            raise ServiceError("validation_error", "Invitation role must be requester, agent, or admin.")
        request = {"email": email, "role": role}
        raw_token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        with self.pool.transaction(user_id, org_id) as conn:
            actor_role = _membership(conn, user_id, org_id)
            _require_role(actor_role, "admin")
            digest, replay = _idempotency_begin(conn, org_id, user_id, idempotency_key, request)
            if replay is not None:
                return replay
            try:
                conn.execute(
                    "SELECT app.consume_quota('invitation_org_day', %s, 50, 86400)",
                    (org_id,),
                )
            except Exception as error:
                if getattr(error, "sqlstate", None) == "54000":
                    raise ServiceError("quota_exceeded", "Daily invitation limit reached.", 429) from error
                raise
            row = conn.execute(
                """INSERT INTO public.invitations
                   (org_id, email, role, token_hash, created_by, expires_at)
                   VALUES (%s, %s, %s, %s, %s, now() + interval '7 days')
                   RETURNING id, email, role, expires_at""",
                (org_id, email, role, token_hash, user_id),
            ).fetchone()
            result = _json(row)
            _audit(conn, org_id, user_id, "invitation.created", "invitation", str(row["id"]), request_id)
            _enqueue_email(
                conn, org_id, None, email, "invitation",
                {"invitation_id": str(row["id"]), "token": raw_token, "role": role},
            )
            _idempotency_finish(conn, org_id, user_id, idempotency_key, digest, result)
            return result

    def accept(self, user_id: UUID, *, token: str, idempotency_key: str) -> dict[str, Any]:
        if not isinstance(token, str) or not 20 <= len(token) <= 256:
            raise ServiceError("invalid_invitation", "Invitation is invalid or expired.", 400)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        request = {"token_hash": token_hash}
        with self.pool.transaction(user_id, None) as conn:
            digest, replay = _user_idempotency_begin(conn, user_id, idempotency_key, request)
            if replay is not None:
                return replay
            try:
                org_id = conn.execute(
                    "SELECT app.accept_invitation(%s) AS org_id",
                    (token_hash,),
                ).fetchone()["org_id"]
            except Exception as error:
                if getattr(error, "sqlstate", None) in {"28000", "42501"}:
                    raise ServiceError("invalid_invitation", "Invitation is invalid or expired.", 400) from error
                raise
            result = {"org_id": str(org_id), "status": "accepted"}
            _user_idempotency_finish(conn, user_id, idempotency_key, digest, result)
            return result


class OrganizationAdminService:
    def __init__(self, pool: TenantConnectionPool):
        self.pool = pool

    def list_members(self, user_id: UUID, org_id: UUID, *, cursor: UUID | None = None,
                    limit: int = 50) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ServiceError("validation_error", "limit must be between 1 and 100.", 422)
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            _require_role(role, "admin")
            rows = conn.execute(
                """SELECT m.user_id, m.role, m.status, m.created_at, m.updated_at,
                          app.email_for_user(m.user_id) AS email
                   FROM public.memberships AS m
                   WHERE m.org_id = %s AND (%s::uuid IS NULL OR m.user_id > %s)
                   ORDER BY m.user_id LIMIT %s""",
                (org_id, cursor, cursor, limit + 1),
            ).fetchall()
            return [_json(row) for row in rows]


    def update_member(self, user_id: UUID, org_id: UUID, member_id: UUID, *,
                      role: str | None = None, status: str | None = None,
                      request_id: str | None = None) -> dict[str, Any]:
        if role is not None and role not in {"requester", "agent", "admin", "owner"}:
            raise ServiceError("validation_error", "Invalid member role.")
        if status is not None and status not in {"active", "suspended"}:
            raise ServiceError("validation_error", "Invalid membership status.")
        if role is None and status is None:
            raise ServiceError("validation_error", "At least one membership field must change.")
        with self.pool.transaction(user_id, org_id) as conn:
            actor_role = _membership(conn, user_id, org_id)
            _require_role(actor_role, "admin")
            target = conn.execute(
                """SELECT user_id, role, status FROM public.memberships
                   WHERE org_id = %s AND user_id = %s""",
                (org_id, member_id),
            ).fetchone()
            if target is None:
                raise ServiceError("not_found", "Member not found.", 404)
            if target["role"] == "owner" and actor_role != "owner":
                raise ServiceError("forbidden", "Only an owner can change an owner's membership.", 403)
            target = conn.execute(
                """SELECT user_id, role, status FROM public.memberships
                   WHERE org_id = %s AND user_id = %s FOR UPDATE""",
                (org_id, member_id),
            ).fetchone()
            if target is None:
                current = conn.execute(
                    "SELECT role FROM public.memberships WHERE org_id = %s AND user_id = %s",
                    (org_id, member_id),
                ).fetchone()
                if current is not None and current["role"] == "owner" and actor_role != "owner":
                    raise ServiceError("forbidden", "Only an owner can change an owner's membership.", 403)
                raise ServiceError("not_found", "Member not found.", 404)
            if member_id == user_id and status == "suspended":
                raise ServiceError("self_suspension_not_allowed", "Ask another organization administrator to suspend your membership.", 409)
            if role == "owner" and actor_role != "owner":
                raise ServiceError("forbidden", "Only an owner can grant ownership.", 403)
            try:
                updated = conn.execute(
                    """UPDATE public.memberships
                       SET role = COALESCE(%s, role), status = COALESCE(%s, status),
                           updated_at = now()
                       WHERE org_id = %s AND user_id = %s
                       RETURNING user_id, role, status, created_at, updated_at""",
                    (role, status, org_id, member_id),
                ).fetchone()
            except Exception as error:
                if getattr(error, "sqlstate", None) == "23514":
                    raise ServiceError("last_owner", "An organization must retain an active owner.", 409) from error
                raise
            if updated is None:
                raise ServiceError("forbidden", "Membership cannot be changed by this role.", 403)
            _audit(conn, org_id, user_id, "membership.updated", "membership", str(member_id), request_id)
            return _json(updated)


    def remove_member(self, user_id: UUID, org_id: UUID, member_id: UUID, *,
                      request_id: str | None = None) -> None:
        with self.pool.transaction(user_id, org_id) as conn:
            actor_role = _membership(conn, user_id, org_id)
            _require_role(actor_role, "admin")
            target = conn.execute(
                "SELECT role FROM public.memberships WHERE org_id = %s AND user_id = %s",
                (org_id, member_id),
            ).fetchone()
            if target is None:
                raise ServiceError("not_found", "Member not found.", 404)
            if target["role"] == "owner" and actor_role != "owner":
                raise ServiceError("forbidden", "Only an owner can remove an owner.", 403)
            target = conn.execute(
                "SELECT role FROM public.memberships WHERE org_id = %s AND user_id = %s FOR UPDATE",
                (org_id, member_id),
            ).fetchone()
            if target is None:
                current = conn.execute(
                    "SELECT role FROM public.memberships WHERE org_id = %s AND user_id = %s",
                    (org_id, member_id),
                ).fetchone()
                if current is not None and current["role"] == "owner" and actor_role != "owner":
                    raise ServiceError("forbidden", "Only an owner can remove an owner.", 403)
                raise ServiceError("not_found", "Member not found.", 404)
            if member_id == user_id:
                raise ServiceError("self_removal_not_allowed", "Transfer ownership or ask another administrator to remove your membership.", 409)
            try:
                updated = conn.execute(
                    """UPDATE public.memberships SET status = 'suspended', updated_at = now()
                       WHERE org_id = %s AND user_id = %s
                       RETURNING user_id""",
                    (org_id, member_id),
                ).fetchone()
                if updated is None:
                    raise ServiceError("forbidden", "Membership cannot be removed by this role.", 403)
            except Exception as error:
                if getattr(error, "sqlstate", None) == "23514":
                    raise ServiceError("last_owner", "An organization must retain an active owner.", 409) from error
                raise
            _audit(conn, org_id, user_id, "membership.removed", "membership", str(member_id), request_id)


    def transfer_owner(self, user_id: UUID, org_id: UUID, new_owner_id: UUID, *,
                       request_id: str | None = None) -> None:
        with self.pool.transaction(user_id, org_id) as conn:
            actor_role = _membership(conn, user_id, org_id)
            if actor_role != "owner":
                raise ServiceError("forbidden", "Only the current owner can transfer ownership.", 403)
            target = conn.execute(
                """SELECT role, status FROM public.memberships
                   WHERE org_id = %s AND user_id = %s FOR UPDATE""",
                (org_id, new_owner_id),
            ).fetchone()
            if target is None or target["status"] != "active":
                raise ServiceError("invalid_owner", "The new owner must be an active member.", 422)
            if new_owner_id == user_id:
                return
            conn.execute(
                """UPDATE public.memberships SET role = 'owner', updated_at = now()
                   WHERE org_id = %s AND user_id = %s""",
                (org_id, new_owner_id),
            )
            conn.execute(
                """UPDATE public.memberships SET role = 'admin', updated_at = now()
                   WHERE org_id = %s AND user_id = %s""",
                (org_id, user_id),
            )
            _audit(conn, org_id, user_id, "organization.owner_transferred", "membership", str(new_owner_id), request_id)

    def list_invitations(self, user_id: UUID, org_id: UUID, *, cursor: UUID | None = None,
                         limit: int = 50) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ServiceError("validation_error", "limit must be between 1 and 100.", 422)
        with self.pool.transaction(user_id, org_id) as conn:
            _require_role(_membership(conn, user_id, org_id), "admin")
            rows = conn.execute(
                """SELECT id, email, role, expires_at, accepted_at, created_at
                   FROM public.invitations
                   WHERE org_id = %s AND (%s::uuid IS NULL OR id < %s)
                   ORDER BY id DESC LIMIT %s""",
                (org_id, cursor, cursor, limit + 1),
            ).fetchall()
            return [_json(row) for row in rows]


    def revoke_invitation(self, user_id: UUID, org_id: UUID, invitation_id: UUID, *,
                          request_id: str | None = None) -> None:
        with self.pool.transaction(user_id, org_id) as conn:
            _require_role(_membership(conn, user_id, org_id), "admin")
            revoked = conn.execute(
                "SELECT app.revoke_invitation(%s) AS revoked",
                (invitation_id,),
            ).fetchone()["revoked"]
            if not revoked:
                raise ServiceError("not_found", "Invitation not found.", 404)
            _audit(conn, org_id, user_id, "invitation.revoked", "invitation", str(invitation_id), request_id)

    def list_audit(self, user_id: UUID, org_id: UUID, *, cursor: int | None = None,
                   limit: int = 50) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ServiceError("validation_error", "limit must be between 1 and 100.", 422)
        if cursor is not None and (isinstance(cursor, bool) or not isinstance(cursor, int) or cursor < 1):
            raise ServiceError("validation_error", "cursor must be a positive audit event ID.", 422)
        with self.pool.transaction(user_id, org_id) as conn:
            _require_role(_membership(conn, user_id, org_id), "admin")
            rows = conn.execute(
                """SELECT id, actor_id, action, target_type, target_id, outcome,
                          request_id, metadata, created_at
                   FROM public.audit_events
                   WHERE org_id = %s AND (%s::bigint IS NULL OR id < %s)
                   ORDER BY id DESC LIMIT %s""",
                (org_id, cursor, cursor, limit + 1),
            ).fetchall()
            return [_json(row) for row in rows]


    def usage(self, user_id: UUID, org_id: UUID, *, days: int = 30) -> list[dict[str, Any]]:
        if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 90:
            raise ServiceError("validation_error", "days must be between 1 and 90.")
        with self.pool.transaction(user_id, org_id) as conn:
            _require_role(_membership(conn, user_id, org_id), "admin")
            rows = conn.execute(
                """SELECT day, sum(requests) AS requests,
                          sum(input_tokens) AS input_tokens,
                          sum(output_tokens) AS output_tokens
                   FROM public.usage_daily
                   WHERE org_id = %s AND day >= current_date - (%s - 1)
                   GROUP BY day ORDER BY day DESC""",
                (org_id, days),
            ).fetchall()
            return [_json(row) for row in rows]


class ConversationService:
    def __init__(self, pool: TenantConnectionPool):
        self.pool = pool

    def create(self, user_id: UUID, org_id: UUID, *, title: str,
               idempotency_key: str, request_id: str | None = None) -> dict[str, Any]:
        title = title.strip() if isinstance(title, str) else ""
        if not 1 <= len(title) <= 200:
            raise ServiceError("validation_error", "Conversation title must be 1 to 200 characters.")
        with self.pool.transaction(user_id, org_id) as conn:
            _membership(conn, user_id, org_id)
            request = {"title": title}
            digest, replay = _idempotency_begin(conn, org_id, user_id, idempotency_key, request)
            if replay is not None:
                return replay
            row = conn.execute(
                """INSERT INTO public.conversations(org_id, user_id, title)
                   VALUES (%s, %s, %s)
                   RETURNING id, title, created_at, updated_at""",
                (org_id, user_id, title),
            ).fetchone()
            result = _json(row)
            _audit(conn, org_id, user_id, "conversation.created", "conversation", str(row["id"]), request_id)
            _idempotency_finish(conn, org_id, user_id, idempotency_key, digest, result)
            return result

    def list(self, user_id: UUID, org_id: UUID, *, cursor: UUID | None = None,
             limit: int = 50) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ServiceError("validation_error", "limit must be between 1 and 100.", 422)
        with self.pool.transaction(user_id, org_id) as conn:
            role = _membership(conn, user_id, org_id)
            rows = conn.execute(
                """SELECT id, user_id, title, created_at, updated_at
                   FROM public.conversations
                   WHERE org_id = %s AND deleted_at IS NULL
                     AND (%s = false OR user_id = %s)
                     AND (%s::uuid IS NULL OR id < %s)
                   ORDER BY id DESC LIMIT %s""",
                (org_id, role == "requester", user_id, cursor, cursor, limit + 1),
            ).fetchall()
            return [_json(row) for row in rows]


    def get(self, user_id: UUID, org_id: UUID, conversation_id: UUID) -> dict[str, Any]:
        with self.pool.transaction(user_id, org_id) as conn:
            _membership(conn, user_id, org_id)
            row = conn.execute(
                """SELECT id, user_id, title, created_at, updated_at
                   FROM public.conversations
                   WHERE org_id = %s AND id = %s AND deleted_at IS NULL""",
                (org_id, conversation_id),
            ).fetchone()
            if row is None:
                raise ServiceError("not_found", "Conversation not found.", 404)
            messages = conn.execute(
                """SELECT id, role, content, citations, created_at
                   FROM public.messages
                   WHERE org_id = %s AND conversation_id = %s
                   ORDER BY created_at DESC, id DESC LIMIT 101""",
                (org_id, conversation_id),
            ).fetchall()
            result = _json(row)
            result["messages_truncated"] = len(messages) > 100
            result["messages"] = [_json(item) for item in reversed(messages[:100])]
            return result

    def add_user_message(self, user_id: UUID, org_id: UUID, conversation_id: UUID, *,
                         content: str, idempotency_key: str,
                         request_id: str | None = None) -> dict[str, Any]:
        content = content.strip() if isinstance(content, str) else ""
        if not 1 <= len(content) <= 4000:
            raise ServiceError("validation_error", "Message must be 1 to 4000 characters.")
        with self.pool.transaction(user_id, org_id) as conn:
            _membership(conn, user_id, org_id)
            request = {"conversation_id": str(conversation_id), "content": content}
            digest, replay = _idempotency_begin(conn, org_id, user_id, idempotency_key, request)
            if replay is not None:
                return replay
            try:
                conn.execute(
                    "SELECT app.consume_quota('user_minute', %s, 10, 60)",
                    (user_id,),
                )
                conn.execute(
                    "SELECT app.consume_quota('user_day', %s, 100, 86400)",
                    (user_id,),
                )
                conn.execute(
                    "SELECT app.consume_quota('org_day', %s, 1000, 86400)",
                    (org_id,),
                )
            except Exception as error:
                if getattr(error, "sqlstate", None) == "54000":
                    raise ServiceError("quota_exceeded", "Chat request quota exceeded.", 429) from error
                raise
            conversation = conn.execute(
                """SELECT id FROM public.conversations
                   WHERE org_id = %s AND id = %s AND user_id = %s AND deleted_at IS NULL
                   FOR UPDATE""",
                (org_id, conversation_id, user_id),
            ).fetchone()
            if conversation is None:
                raise ServiceError("not_found", "Conversation not found.", 404)
            row = conn.execute(
                """INSERT INTO public.messages(org_id, conversation_id, user_id, role, content)
                   VALUES (%s, %s, %s, 'user', %s)
                   RETURNING id, role, content, created_at""",
                (org_id, conversation_id, user_id, content),
            ).fetchone()
            conn.execute(
                "UPDATE public.conversations SET updated_at = now() WHERE org_id = %s AND id = %s",
                (org_id, conversation_id),
            )
            result = _json(row)
            _audit(conn, org_id, user_id, "conversation.message.created", "conversation", str(conversation_id), request_id)
            _idempotency_finish(conn, org_id, user_id, idempotency_key, digest, result)
            return result

    def delete(self, user_id: UUID, org_id: UUID, conversation_id: UUID, *,
               request_id: str | None = None) -> None:
        with self.pool.transaction(user_id, org_id) as conn:
            _membership(conn, user_id, org_id)
            row = conn.execute(
                """DELETE FROM public.conversations
                   WHERE org_id = %s AND id = %s AND user_id = %s
                   RETURNING id""",
                (org_id, conversation_id, user_id),
            ).fetchone()
            if row is None:
                raise ServiceError("not_found", "Conversation not found.", 404)
            _audit(conn, org_id, user_id, "conversation.deleted", "conversation", str(conversation_id), request_id)


class GlobalTokenBudgetService:
    def __init__(self, pool: TenantConnectionPool):
        self.pool = pool

    def reserve(self, user_id: UUID, org_id: UUID, *,
                daily_budget: int, reserved_tokens: int = 4000) -> UUID:
        if isinstance(daily_budget, bool) or not isinstance(daily_budget, int) or daily_budget < 1:
            raise ServiceError("configuration_error", "DAILY_TOKEN_BUDGET must be a positive integer.", 503)
        if isinstance(reserved_tokens, bool) or not isinstance(reserved_tokens, int) or not 1 <= reserved_tokens <= daily_budget:
            raise ServiceError("validation_error", "Invalid token reservation.")
        with self.pool.transaction(user_id, org_id) as conn:
            _membership(conn, user_id, org_id)
            try:
                row = conn.execute(
                    "SELECT app.reserve_global_token_budget(%s, %s) AS reservation_id",
                    (daily_budget, reserved_tokens),
                ).fetchone()
            except Exception as error:
                if getattr(error, "sqlstate", None) == "54000":
                    raise ServiceError("quota_exceeded", "Global daily token budget exhausted.", 429) from error
                raise
            return row["reservation_id"]

    def settle(self, user_id: UUID, org_id: UUID, reservation_id: UUID, *,
               actual_tokens: int) -> None:
        if isinstance(actual_tokens, bool) or not isinstance(actual_tokens, int) or actual_tokens < 0:
            raise ServiceError("validation_error", "actual_tokens must be a non-negative integer.")
        with self.pool.transaction(user_id, org_id) as conn:
            _membership(conn, user_id, org_id)
            try:
                conn.execute(
                    "SELECT app.settle_global_token_budget(%s, %s)",
                    (reservation_id, actual_tokens),
                )
            except Exception as error:
                if getattr(error, "sqlstate", None) == "22023":
                    raise ServiceError("invalid_reservation", "Token reservation is invalid or already settled.", 409) from error
                raise
