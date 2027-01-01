"""Supabase-Auth-authenticated HTTP entry point for the helpdesk service."""
from __future__ import annotations

import asyncio
import json
import os
import re
import threading
import time
import uuid
from contextlib import asynccontextmanager
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request as StarletteRequest
from starlette.responses import JSONResponse
from starlette.routing import Route
from src.m7_observability import MetricsMiddleware, SecurityHeadersMiddleware, metrics_endpoint

load_dotenv()

MAX_BODY_BYTES = 8192
MAX_TOKEN_CHARS = 8192
MAX_MESSAGE_CHARS = 4000
MAX_CONCURRENT_REQUESTS = 8
REQUEST_TIMEOUT_SECONDS = 120
_request_slots = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} must be configured")
    return value


def _allowed_hosts() -> list[str]:
    hosts = [x.strip() for x in os.getenv("ALLOWED_HOSTS", "localhost").split(",") if x.strip()]
    if not hosts or "*" in hosts:
        raise RuntimeError("ALLOWED_HOSTS must contain explicit hostnames")
    return hosts


def _allowed_origins() -> list[str]:
    origins = [x.strip() for x in os.getenv(
        "FRONTEND_ORIGINS", "http://localhost:3000"
    ).split(",") if x.strip()]
    if not origins or "*" in origins:
        raise RuntimeError("FRONTEND_ORIGINS must contain explicit origins")
    if any(not origin.startswith(("https://", "http://localhost")) for origin in origins):
        raise RuntimeError("FRONTEND_ORIGINS must use HTTPS outside local development")
    return origins


def _validate_auth_configuration() -> None:
    base = _required("SUPABASE_URL").rstrip("/")
    key = _required("SUPABASE_PUBLISHABLE_KEY")
    development = os.getenv("ENVIRONMENT", "production").lower() == "development"
    if not base.startswith("https://") and not (
        development and base.startswith("http://localhost")
    ):
        raise RuntimeError("SUPABASE_URL must use HTTPS outside local development")
    if not key.startswith(("sb_publishable_", "eyJ")):
        raise RuntimeError("SUPABASE_PUBLISHABLE_KEY must be a Supabase publishable key")


def _verified_identity(request: StarletteRequest) -> str:
    scheme, separator, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not separator or not token or len(token) > MAX_TOKEN_CHARS:
        raise PermissionError("Invalid bearer credentials")

    base = _required("SUPABASE_URL").rstrip("/")
    key = _required("SUPABASE_PUBLISHABLE_KEY")
    auth_request = Request(
        base + "/auth/v1/user",
        headers={
            "apikey": key,
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urlopen(auth_request, timeout=5) as response:
            user = json.loads(response.read(16384))
    except HTTPError as error:
        if error.code in (400, 401, 403):
            raise PermissionError("Invalid bearer credentials") from error
        raise RuntimeError("Supabase Auth is unavailable") from error
    except (URLError, TimeoutError, json.JSONDecodeError, OSError) as error:
        raise RuntimeError("Supabase Auth is unavailable") from error

    subject = user.get("id") if isinstance(user, dict) else None
    if not isinstance(subject, str):
        raise PermissionError("Invalid bearer credentials")
    try:
        return str(uuid.UUID(subject))
    except ValueError as error:
        raise PermissionError("Invalid bearer credentials") from error


async def health(_: StarletteRequest) -> JSONResponse:
    return JSONResponse({"status": "ok"})


def _readiness_error_detail(error: Exception) -> str:
    if not isinstance(error, HTTPError):
        return type(error).__name__
    detail = f"HTTP {error.code}"
    try:
        payload = json.loads(error.read(2048))
        api_error = payload.get("error", {}) if isinstance(payload, dict) else {}
        message = api_error.get("message") if isinstance(api_error, dict) else None
        if isinstance(message, str):
            message = " ".join(message.split())[:160]
            if message:
                return f"{detail}: {message}"
    except (OSError, ValueError, json.JSONDecodeError):
        pass
    return detail


def _readiness_failure_detail(error: Exception) -> str:
    """Return only a failure category; never log provider or connection details."""
    if isinstance(error, HTTPError):
        return f"HTTPError: status_{error.code}"
    message = str(error).lower()
    categories = (
        (("password authentication failed", "authentication failed", "invalid password"), "authentication_rejected"),
        (("could not translate host name", "name or service not known"), "host_unresolved"),
        (("connection timed out", "operation timed out", "timeout expired"), "connection_timeout"),
        (("connection refused",), "connection_refused"),
        (("no route to host", "network is unreachable"), "network_unreachable"),
        (("ssl", "tls"), "tls_error"),
    )
    for needles, category in categories:
        if any(needle in message for needle in needles):
            return f"{type(error).__name__}: {category}"
    return f"{type(error).__name__}: probe_failed"


_readiness_lock = threading.Lock()
_readiness_cache = {"checked_at": 0.0, "status": "unknown", "error_type": None}

def _cached_readiness_probe() -> tuple[str, str | None]:
    with _readiness_lock:
        if time.monotonic() - _readiness_cache["checked_at"] < 60:
            return _readiness_cache["status"], _readiness_cache["error_type"]
        from src.model_provider import probe_chat_model
        try:
            probe_chat_model()
        except Exception as error:
            status, error_type = "model", _readiness_failure_detail(error)
        else:
            try:
                from src.m3_api import _pool
                _pool().check_connection()
            except Exception as error:
                status, error_type = "database", _readiness_failure_detail(error)
            else:
                status, error_type = "ready", None
        _readiness_cache.update(checked_at=time.monotonic(), status=status, error_type=error_type)
        return status, error_type

async def readiness(_: StarletteRequest) -> JSONResponse:
    try:
        status, error_type = await asyncio.wait_for(asyncio.to_thread(_cached_readiness_probe), timeout=8)
    except Exception as error:
        status, error_type = "timeout", type(error).__name__
    if status != "ready":
        print(f"Readiness probe failed: {status} ({error_type})", flush=True)
        return JSONResponse({"status": "not_ready"}, status_code=503)
    return JSONResponse({"status": "ready"})


async def _read_limited_body(request: StarletteRequest) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            size = int(declared)
        except ValueError as error:
            raise ValueError("Invalid content length") from error
        if size < 0 or size > MAX_BODY_BYTES:
            raise OverflowError("Request body too large")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY_BYTES:
            raise OverflowError("Request body too large")
        body.extend(chunk)
    return bytes(body)


async def chat(request: StarletteRequest) -> JSONResponse:
    if os.getenv("CHAT_ENABLED", "true").strip().lower() not in {"1", "true", "yes", "on"}:
        return JSONResponse({"error": "Chat is temporarily disabled."}, status_code=503)
    try:
        user_id = await asyncio.to_thread(_verified_identity, request)
    except PermissionError:
        return JSONResponse({"error": "Unauthorized."}, status_code=401)
    except (RuntimeError, OSError, ValueError):
        return JSONResponse({"error": "Authentication service unavailable."}, status_code=503)

    try:
        body = await _read_limited_body(request)
    except OverflowError:
        return JSONResponse({"error": "Request is too large."}, status_code=413)
    except ValueError:
        return JSONResponse({"error": "Invalid request."}, status_code=400)
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"error": "Request body must be valid JSON."}, status_code=400)
    question = payload.get("message") if isinstance(payload, dict) else None
    if not isinstance(question, str) or not question.strip() or len(question) > MAX_MESSAGE_CHARS:
        return JSONResponse({"error": "message must be 1 to 4000 characters."}, status_code=400)
    if _request_slots.locked():
        return JSONResponse({"error": "Service is busy. Retry shortly."}, status_code=429)
    try:
        async with _request_slots:
            from src.graph import get_service_graph
            graph = await get_service_graph(user_id)
            result = await asyncio.wait_for(
                graph.ainvoke({"messages": [("user", question.strip())]}),
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
        answer = result["messages"][-1].content
        return JSONResponse({
            "answer": answer if isinstance(answer, str) else str(answer),
            "sources": result.get("context", ""),
        })
    except asyncio.TimeoutError:
        return JSONResponse({"error": "Request timed out. Retry shortly."}, status_code=504)
    except Exception:
        return JSONResponse({"error": "Request could not be completed."}, status_code=503)


async def startup() -> None:
    _validate_auth_configuration()
    _allowed_hosts()
    _allowed_origins()


@asynccontextmanager
async def lifespan(_: Starlette):
    await startup()
    yield
    from src.graph import close_service_graphs
    await close_service_graphs()
    from src.m7_api import close_lifecycle
    close_lifecycle()
    from src.m3_api import close_pool
    close_pool()
    from src.m5_api import close_knowledge
    close_knowledge()


from src.m3_api import (
    accept_invitation as m3_accept_invitation,
    create_comment as m3_create_comment,
    create_invitation as m3_create_invitation,
    create_ticket as m3_create_ticket,
    create_workspace as m3_create_workspace,
    add_conversation_message as m3_add_conversation_message,
    create_conversation as m3_create_conversation,
    delete_conversation as m3_delete_conversation,
    get_conversation as m3_get_conversation,
    get_usage as m3_get_usage,
    list_audit as m3_list_audit,
    list_conversations as m3_list_conversations,
    list_invitations as m3_list_invitations,
    list_members as m3_list_members,
    remove_member as m3_remove_member,
    revoke_invitation as m3_revoke_invitation,
    transfer_owner as m3_transfer_owner,
    update_member as m3_update_member,
    get_ticket as m3_get_ticket,
    list_tickets as m3_list_tickets,
    me as m3_me,
    update_ticket as m3_update_ticket,
)

from src.m4_api import (
    add_conversation_message as m4_add_conversation_message,
    confirm_pending_action as m4_confirm_pending_action,
)

from src.m7_api import (
    cancel_account_deletion as m7_cancel_account_deletion,
    cancel_organization_deletion as m7_cancel_organization_deletion,
    export_organization as m7_export_organization,
    request_account_deletion as m7_request_account_deletion,
    request_organization_deletion as m7_request_organization_deletion,
)

from src.m5_api import (
    archive_document as m5_archive_document,
    create_document as m5_create_document,
    get_citation as m5_get_citation,
    get_document as m5_get_document,
    list_documents as m5_list_documents,
    preview_document as m5_preview_document,
    publish_document as m5_publish_document,
    rollback_document as m5_rollback_document,
    update_document as m5_update_document,
)

app = Starlette(
    routes=[
        Route("/healthz", health, methods=["GET"]),
        Route("/readyz", readiness, methods=["GET"]),
        Route("/internal/metrics", metrics_endpoint, methods=["GET"]),
        Route("/api/chat", chat, methods=["POST"]),
        Route("/v1/me", m3_me, methods=["GET"]),
        Route("/v1/orgs", m3_create_workspace, methods=["POST"]),
        Route("/v1/account/deletion-request", m7_request_account_deletion, methods=["POST"]),
        Route("/v1/account/deletion-request", m7_cancel_account_deletion, methods=["DELETE"]),
        Route("/v1/orgs/{org_id:uuid}/export", m7_export_organization, methods=["POST"]),
        Route("/v1/orgs/{org_id:uuid}", m7_request_organization_deletion, methods=["DELETE"]),
        Route("/v1/orgs/{org_id:uuid}/deletion-request/cancel", m7_cancel_organization_deletion, methods=["POST"]),
        Route("/v1/invitations/accept", m3_accept_invitation, methods=["POST"]),
        Route("/v1/orgs/{org_id:uuid}/invitations", m3_create_invitation, methods=["POST"]),
        Route("/v1/orgs/{org_id:uuid}/invitations", m3_list_invitations, methods=["GET"]),
        Route("/v1/orgs/{org_id:uuid}/invitations/{invitation_id:uuid}", m3_revoke_invitation, methods=["DELETE"]),
        Route("/v1/orgs/{org_id:uuid}/members", m3_list_members, methods=["GET"]),
        Route("/v1/orgs/{org_id:uuid}/members/{member_id:uuid}", m3_update_member, methods=["PATCH"]),
        Route("/v1/orgs/{org_id:uuid}/members/{member_id:uuid}", m3_remove_member, methods=["DELETE"]),
        Route("/v1/orgs/{org_id:uuid}/owner/transfer", m3_transfer_owner, methods=["POST"]),
        Route("/v1/orgs/{org_id:uuid}/audit", m3_list_audit, methods=["GET"]),
        Route("/v1/orgs/{org_id:uuid}/usage", m3_get_usage, methods=["GET"]),
        Route("/v1/orgs/{org_id:uuid}/kb/documents", m5_create_document, methods=["POST"]),
        Route("/v1/orgs/{org_id:uuid}/kb/documents", m5_list_documents, methods=["GET"]),
        Route("/v1/orgs/{org_id:uuid}/kb/citations/{chunk_id:uuid}", m5_get_citation, methods=["GET"]),
        Route("/v1/orgs/{org_id:uuid}/kb/documents/{document_id:uuid}", m5_get_document, methods=["GET"]),
        Route("/v1/orgs/{org_id:uuid}/kb/documents/{document_id:uuid}", m5_update_document, methods=["PUT"]),
        Route("/v1/orgs/{org_id:uuid}/kb/documents/{document_id:uuid}", m5_archive_document, methods=["DELETE"]),
        Route("/v1/orgs/{org_id:uuid}/kb/documents/{document_id:uuid}/versions/{version:int}/preview", m5_preview_document, methods=["GET"]),
        Route("/v1/orgs/{org_id:uuid}/kb/documents/{document_id:uuid}/publish", m5_publish_document, methods=["POST"]),
        Route("/v1/orgs/{org_id:uuid}/kb/documents/{document_id:uuid}/rollback", m5_rollback_document, methods=["POST"]),
        Route("/v1/orgs/{org_id:uuid}/conversations", m3_create_conversation, methods=["POST"]),
        Route("/v1/orgs/{org_id:uuid}/conversations", m3_list_conversations, methods=["GET"]),
        Route("/v1/orgs/{org_id:uuid}/conversations/{conversation_id:uuid}", m3_get_conversation, methods=["GET"]),
        Route("/v1/orgs/{org_id:uuid}/conversations/{conversation_id:uuid}", m3_delete_conversation, methods=["DELETE"]),
        Route("/v1/orgs/{org_id:uuid}/conversations/{conversation_id:uuid}/messages", m4_add_conversation_message, methods=["POST"]),
        Route("/v1/orgs/{org_id:uuid}/pending-actions/{action_id:uuid}/confirm", m4_confirm_pending_action, methods=["POST"]),
        Route("/v1/orgs/{org_id:uuid}/tickets", m3_list_tickets, methods=["GET"]),
        Route("/v1/orgs/{org_id:uuid}/tickets", m3_create_ticket, methods=["POST"]),
        Route("/v1/orgs/{org_id:uuid}/tickets/{number:int}", m3_get_ticket, methods=["GET"]),
        Route("/v1/orgs/{org_id:uuid}/tickets/{number:int}", m3_update_ticket, methods=["PATCH"]),
        Route("/v1/orgs/{org_id:uuid}/tickets/{number:int}/comments", m3_create_comment, methods=["POST"]),
    ],
    lifespan=lifespan,
    middleware=[
        Middleware(SecurityHeadersMiddleware),
        Middleware(MetricsMiddleware),
        Middleware(CORSMiddleware, allow_origins=_allowed_origins(), allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"], max_age=600),
        Middleware(TrustedHostMiddleware, allowed_hosts=_allowed_hosts()),
    ],
)
