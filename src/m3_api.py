"""Versioned M3 HTTP surface for the first transactional service slice.

JWT verification uses asymmetric Supabase JWKS when SUPABASE_JWKS_URL is
configured and SUPABASE_JWT_MODE=jwks. Until a project has confirmed asymmetric
keys, the conservative Auth /auth/v1/user validation path remains available.
"""
from __future__ import annotations

import json
import os
import uuid
from functools import lru_cache
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request as StarletteRequest
from starlette.responses import JSONResponse

from src.m3_services import (
    ConversationService, InvitationService, OrganizationAdminService,
    ServiceError, TicketService, WorkspaceService,
)
from src.tenant_db import TenantConnectionPool


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class WorkspaceCreate(StrictModel):
    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=2, max_length=63)

    @field_validator("name")
    @classmethod
    def valid_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must not be blank")
        return value.strip()

    @field_validator("slug")
    @classmethod
    def valid_slug(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("slug must not be blank")
        return value.strip().lower()


class InvitationCreate(StrictModel):
    email: str = Field(min_length=3, max_length=320)
    role: str = "requester"


class InvitationAccept(StrictModel):
    token: str = Field(min_length=20, max_length=256)


class ConversationCreate(StrictModel):
    title: str = Field(min_length=1, max_length=200)


class MessageCreate(StrictModel):
    content: str = Field(min_length=1, max_length=4000)


class MemberPatch(StrictModel):
    role: str | None = None
    status: str | None = None


class OwnerTransfer(StrictModel):
    new_owner_id: UUID


class TicketCreate(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=20000)
    priority: str = "medium"

    @field_validator("title", "description")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()

    @field_validator("priority")
    @classmethod
    def valid_priority(cls, value: str) -> str:
        if value not in {"low", "medium", "high"}:
            raise ValueError("priority must be low, medium, or high")
        return value


class TicketPatch(StrictModel):
    expected_version: int = Field(ge=1)
    status: str | None = None
    priority: str | None = None
    assignee_id: UUID | None = None


class CommentCreate(StrictModel):
    body: str = Field(min_length=1, max_length=10000)
    internal: bool = False

    @field_validator("body")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


@lru_cache(maxsize=1)
def _pool() -> TenantConnectionPool:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        # M2's historical environment name is retained for local compatibility.
        database_url = os.getenv("SUPABASE_DB_URL", "").strip()
    if not database_url:
        raise RuntimeError("DATABASE_URL must be configured with the app_api role")
    return TenantConnectionPool(
        database_url,
        min_size=int(os.getenv("DB_POOL_MIN_SIZE", "1")),
        max_size=int(os.getenv("DB_POOL_MAX_SIZE", "10")),
        timeout=float(os.getenv("DB_POOL_TIMEOUT_SECONDS", "5")),
        sslmode=os.getenv("DB_SSLMODE", "require"),
    )


@lru_cache(maxsize=1)
def services() -> TicketService:
    return TicketService(_pool())


@lru_cache(maxsize=1)
def workspaces() -> WorkspaceService:
    return WorkspaceService(_pool())


@lru_cache(maxsize=1)
def invitations() -> InvitationService:
    return InvitationService(_pool())


@lru_cache(maxsize=1)
def organization_admin() -> OrganizationAdminService:
    return OrganizationAdminService(_pool())


@lru_cache(maxsize=1)
def conversations() -> ConversationService:
    return ConversationService(_pool())


def close_pool() -> None:
    if _pool.cache_info().currsize:
        _pool().close()
    services.cache_clear()
    workspaces.cache_clear()
    invitations.cache_clear()
    organization_admin.cache_clear()
    conversations.cache_clear()
    _jwks_client.cache_clear()
    _pool.cache_clear()


@lru_cache(maxsize=4)
def _jwks_client(url: str):
    import jwt
    from jwt import PyJWKClient
    return PyJWKClient(url, cache_jwk_set=True, lifespan=300)


def _list_memberships(user_id: UUID):
    with _pool().transaction(user_id, None) as conn:
        return conn.execute("SELECT * FROM app.list_my_memberships()").fetchall()


def _verified_subject(request: StarletteRequest) -> UUID:
    scheme, separator, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not separator or not token or len(token) > 8192:
        raise ServiceError("unauthorized", "Valid bearer credentials are required.", 401)

    base = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    if not base.startswith("https://"):
        raise ServiceError("auth_unavailable", "Authentication service is unavailable.", 503)

    mode = os.getenv("SUPABASE_JWT_MODE", "remote").strip().lower()
    if mode == "jwks":
        jwks_url = os.getenv("SUPABASE_JWKS_URL", "").strip()
        if not jwks_url.startswith("https://"):
            raise ServiceError("auth_unavailable", "JWT verification is not configured.", 503)
        try:
            import jwt
            from jwt import PyJWKClient
            signing_key = _jwks_client(jwks_url).get_signing_key_from_jwt(token)
            header = jwt.get_unverified_header(token)
            allowed = {"RS256", "ES256", "EdDSA"}
            if header.get("alg") not in allowed:
                raise ServiceError("unauthorized", "Invalid bearer credentials.", 401)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=[header["alg"]],
                audience="authenticated",
                issuer=f"{base}/auth/v1",
                options={"require": ["exp", "iat", "sub", "iss", "aud"]},
            )
            subject = UUID(claims["sub"])
            if not isinstance(claims.get("email", ""), str):
                raise ValueError("invalid email claim")
            return subject
        except ServiceError:
            raise
        except Exception as error:
            raise ServiceError("unauthorized", "Invalid bearer credentials.", 401) from error

    if mode != "remote":
        raise ServiceError("auth_unavailable", "Unsupported JWT verification mode.", 503)
    publishable_key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not publishable_key:
        raise ServiceError("auth_unavailable", "Authentication service is unavailable.", 503)
    auth_request = Request(
        f"{base}/auth/v1/user",
        headers={"apikey": publishable_key, "Authorization": f"Bearer {token}", "Accept": "application/json"},
        method="GET",
    )
    try:
        with urlopen(auth_request, timeout=5) as response:
            user = json.loads(response.read(16384))
        return UUID(user["id"])
    except HTTPError as error:
        if error.code in (400, 401, 403):
            raise ServiceError("unauthorized", "Invalid bearer credentials.", 401) from error
        raise ServiceError("auth_unavailable", "Authentication service is unavailable.", 503) from error
    except (URLError, TimeoutError, OSError, ValueError, KeyError, TypeError) as error:
        raise ServiceError("auth_unavailable", "Authentication service is unavailable.", 503) from error


def _request_id(request: StarletteRequest) -> str:
    supplied = request.headers.get("x-request-id", "").strip()
    if supplied and len(supplied) <= 160 and all(ch.isalnum() or ch in "-_." for ch in supplied):
        return supplied
    return str(uuid.uuid4())


def _error(error: ServiceError, request_id: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": error.code, "message": error.message, "request_id": request_id}},
        status_code=error.status,
    )


async def _payload(request: StarletteRequest, model: type[BaseModel], *, max_bytes: int = 65536):
    declared = request.headers.get("content-length")
    if declared:
        try:
            if int(declared) > max_bytes:
                raise ServiceError("payload_too_large", "Request body is too large.", 413)
        except ValueError as error:
            raise ServiceError("invalid_request", "Invalid content length.", 400) from error
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > max_bytes:
            raise ServiceError("payload_too_large", "Request body is too large.", 413)
        body.extend(chunk)
    try:
        return model.model_validate_json(bytes(body))
    except (json.JSONDecodeError, UnicodeDecodeError, ValidationError, ValueError, TypeError) as error:
        raise ServiceError("validation_error", "Request body is invalid.", 422) from error


def _path_uuid(request: StarletteRequest, parameter: str, message: str) -> UUID:
    try:
        value = request.path_params[parameter]
        return value if isinstance(value, UUID) else UUID(str(value))
    except (ValueError, KeyError, TypeError) as error:
        raise ServiceError("not_found", message, 404) from error


def _org_id(request: StarletteRequest) -> UUID:
    return _path_uuid(request, "org_id", "Organization not found.")


def _page_limit(request: StarletteRequest, default: int = 50) -> int:
    try:
        limit = int(request.query_params.get("limit", str(default)))
    except ValueError as error:
        raise ServiceError("validation_error", "Invalid limit.", 422) from error
    if not 1 <= limit <= 100:
        raise ServiceError("validation_error", "limit must be between 1 and 100.", 422)
    return limit


def _uuid_cursor(request: StarletteRequest) -> UUID | None:
    raw = request.query_params.get("cursor")
    if raw is None:
        return None
    try:
        return UUID(raw)
    except (ValueError, TypeError) as error:
        raise ServiceError("validation_error", "Invalid cursor.", 422) from error


def _integer_cursor(request: StarletteRequest) -> int | None:
    raw = request.query_params.get("cursor")
    if raw is None:
        return None
    try:
        cursor = int(raw)
    except ValueError as error:
        raise ServiceError("validation_error", "Invalid cursor.", 422) from error
    if cursor < 1:
        raise ServiceError("validation_error", "Cursor must be positive.", 422)
    return cursor


async def me(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        rows = await run_in_threadpool(_list_memberships, user_id)
        memberships = [
            {"org_id": str(row["org_id"]), "name": row["organization_name"],
             "slug": row["slug"], "role": row["role"], "status": row["status"]}
            for row in rows
        ]
        return JSONResponse({"user_id": str(user_id), "memberships": memberships})
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def create_workspace(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        payload = await _payload(request, WorkspaceCreate)
        result = await run_in_threadpool(
            workspaces().create, user_id, name=payload.name, slug=payload.slug,
            idempotency_key=request.headers.get("idempotency-key", ""),
        )
        return JSONResponse(result, status_code=201)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def create_invitation(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        payload = await _payload(request, InvitationCreate)
        result = await run_in_threadpool(
            invitations().create, user_id, org_id, email=payload.email,
            role=payload.role, idempotency_key=request.headers.get("idempotency-key", ""),
            request_id=request_id,
        )
        return JSONResponse(result, status_code=201)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def accept_invitation(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        payload = await _payload(request, InvitationAccept)
        result = await run_in_threadpool(
            invitations().accept, user_id, token=payload.token,
            idempotency_key=request.headers.get("idempotency-key", ""),
        )
        return JSONResponse(result)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def list_members(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        limit = _page_limit(request)
        cursor = _uuid_cursor(request)
        items = await run_in_threadpool(
            organization_admin().list_members, user_id, org_id, cursor=cursor, limit=limit
        )
        has_more = len(items) > limit
        items = items[:limit]
        next_cursor = items[-1]["user_id"] if has_more and items else None
        return JSONResponse({"items": items, "next_cursor": next_cursor})
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def update_member(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        member_id = _path_uuid(request, "member_id", "Member not found.")
        payload = await _payload(request, MemberPatch)
        result = await run_in_threadpool(
            organization_admin().update_member, user_id, org_id, member_id,
            role=payload.role, status=payload.status, request_id=request_id,
        )
        return JSONResponse(result)
    except (ValueError, TypeError):
        return _error(ServiceError("not_found", "Member not found.", 404), request_id)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def remove_member(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        member_id = _path_uuid(request, "member_id", "Member not found.")
        await run_in_threadpool(
            organization_admin().remove_member, user_id, org_id, member_id,
            request_id=request_id,
        )
        return JSONResponse({"status": "removed"})
    except (ValueError, TypeError):
        return _error(ServiceError("not_found", "Member not found.", 404), request_id)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def transfer_owner(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        payload = await _payload(request, OwnerTransfer)
        await run_in_threadpool(
            organization_admin().transfer_owner, user_id, org_id, payload.new_owner_id,
            request_id=request_id,
        )
        return JSONResponse({"status": "transferred"})
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def list_invitations(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        limit = _page_limit(request)
        cursor = _uuid_cursor(request)
        items = await run_in_threadpool(
            organization_admin().list_invitations, user_id, org_id, cursor=cursor, limit=limit
        )
        has_more = len(items) > limit
        items = items[:limit]
        next_cursor = items[-1]["id"] if has_more and items else None
        return JSONResponse({"items": items, "next_cursor": next_cursor})
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def revoke_invitation(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        invitation_id = _path_uuid(request, "invitation_id", "Invitation not found.")
        await run_in_threadpool(
            organization_admin().revoke_invitation, user_id, org_id, invitation_id,
            request_id=request_id,
        )
        return JSONResponse({"status": "revoked"})
    except (ValueError, TypeError):
        return _error(ServiceError("not_found", "Invitation not found.", 404), request_id)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def list_audit(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        limit = _page_limit(request)
        cursor = _integer_cursor(request)
        items = await run_in_threadpool(
            organization_admin().list_audit, user_id, org_id, cursor=cursor, limit=limit
        )
        has_more = len(items) > limit
        items = items[:limit]
        next_cursor = items[-1]["id"] if has_more and items else None
        return JSONResponse({"items": items, "next_cursor": next_cursor})
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def get_usage(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        days = int(request.query_params.get("days", "30"))
        result = await run_in_threadpool(organization_admin().usage, user_id, org_id, days=days)
        return JSONResponse({"items": result})
    except ValueError:
        return _error(ServiceError("validation_error", "Invalid days.", 422), request_id)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def create_conversation(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        payload = await _payload(request, ConversationCreate)
        result = await run_in_threadpool(
            conversations().create, user_id, org_id, title=payload.title,
            idempotency_key=request.headers.get("idempotency-key", ""),
            request_id=request_id,
        )
        return JSONResponse(result, status_code=201)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def list_conversations(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        limit = _page_limit(request)
        cursor = _uuid_cursor(request)
        items = await run_in_threadpool(
            conversations().list, user_id, org_id, cursor=cursor, limit=limit
        )
        has_more = len(items) > limit
        items = items[:limit]
        next_cursor = items[-1]["id"] if has_more and items else None
        return JSONResponse({"items": items, "next_cursor": next_cursor})
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def get_conversation(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        conversation_id = _path_uuid(request, "conversation_id", "Conversation not found.")
        result = await run_in_threadpool(conversations().get, user_id, org_id, conversation_id)
        return JSONResponse(result)
    except (ValueError, TypeError):
        return _error(ServiceError("not_found", "Conversation not found.", 404), request_id)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def add_conversation_message(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        conversation_id = _path_uuid(request, "conversation_id", "Conversation not found.")
        payload = await _payload(request, MessageCreate)
        result = await run_in_threadpool(
            conversations().add_user_message, user_id, org_id, conversation_id,
            content=payload.content,
            idempotency_key=request.headers.get("idempotency-key", ""),
            request_id=request_id,
        )
        return JSONResponse(result, status_code=201)
    except (ValueError, TypeError):
        return _error(ServiceError("not_found", "Conversation not found.", 404), request_id)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def delete_conversation(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        conversation_id = _path_uuid(request, "conversation_id", "Conversation not found.")
        await run_in_threadpool(
            conversations().delete, user_id, org_id, conversation_id,
            request_id=request_id,
        )
        return JSONResponse({"status": "deleted"})
    except (ValueError, TypeError):
        return _error(ServiceError("not_found", "Conversation not found.", 404), request_id)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def create_ticket(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        payload = await _payload(request, TicketCreate)
        result = await run_in_threadpool(
            services().create, user_id, org_id, title=payload.title,
            description=payload.description, priority=payload.priority,
            idempotency_key=request.headers.get("idempotency-key", ""),
            request_id=request_id,
        )
        return JSONResponse(result, status_code=201)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def list_tickets(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        raw_limit = request.query_params.get("limit", "50")
        raw_cursor = request.query_params.get("cursor")
        try:
            limit = int(raw_limit)
            cursor = int(raw_cursor) if raw_cursor is not None else None
        except ValueError as error:
            raise ServiceError("validation_error", "Invalid pagination cursor or limit.", 422) from error
        if not 1 <= limit <= 100:
            raise ServiceError("validation_error", "limit must be between 1 and 100.", 422)
        if cursor is not None and cursor < 1:
            raise ServiceError("validation_error", "Cursor must be positive.", 422)
        queue_value = request.query_params.get("queue", "false").lower()
        if queue_value not in {"true", "false"}:
            raise ServiceError("validation_error", "queue must be true or false.", 422)
        queue = queue_value == "true"
        items = await run_in_threadpool(
            services().list, user_id, org_id, cursor=cursor, limit=limit, queue=queue
        )
        has_more = len(items) > limit
        items = items[:limit]
        next_cursor = items[-1]["number"] if has_more and items else None
        return JSONResponse({"items": items, "next_cursor": next_cursor})
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def get_ticket(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        number = int(request.path_params["number"])
        return JSONResponse(await run_in_threadpool(services().get, user_id, org_id, number))
    except (ValueError, TypeError):
        return _error(ServiceError("not_found", "Ticket not found.", 404), request_id)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def update_ticket(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        number = int(request.path_params["number"])
        payload = await _payload(request, TicketPatch)
        result = await run_in_threadpool(
            services().update, user_id, org_id, number,
            expected_version=payload.expected_version, status=payload.status,
            priority=payload.priority, assignee_id=payload.assignee_id,
            request_id=request_id,
        )
        return JSONResponse(result)
    except (ValueError, TypeError):
        return _error(ServiceError("not_found", "Ticket not found.", 404), request_id)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def create_comment(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        org_id = _org_id(request)
        number = int(request.path_params["number"])
        payload = await _payload(request, CommentCreate)
        result = await run_in_threadpool(
            services().add_comment, user_id, org_id, number,
            body=payload.body, internal=payload.internal,
            idempotency_key=request.headers.get("idempotency-key", ""),
            request_id=request_id,
        )
        return JSONResponse(result, status_code=201)
    except (ValueError, TypeError):
        return _error(ServiceError("not_found", "Ticket not found.", 404), request_id)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)

# Latest-head M3 acceptance rerun marker (2027-01-02); no runtime behavior changed.
