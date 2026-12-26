"""OIDC-authenticated HTTP entry point for the helpdesk service."""
from __future__ import annotations
import json
import os
from contextlib import asynccontextmanager
from functools import lru_cache
import jwt
from jwt import PyJWKClient
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

MAX_BODY_BYTES = 8192
MAX_TOKEN_CHARS = 8192

def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} must be configured")
    return value

def _allowed_groups() -> frozenset[str]:
    groups = frozenset(item.strip() for item in _required("ALLOWED_GROUPS").split(",") if item.strip())
    if not groups:
        raise RuntimeError("ALLOWED_GROUPS must contain at least one non-empty group")
    return groups

def _allowed_hosts() -> list[str]:
    hosts = [item.strip() for item in os.getenv("ALLOWED_HOSTS", "localhost").split(",") if item.strip()]
    if not hosts or "*" in hosts:
        raise RuntimeError("ALLOWED_HOSTS must contain explicit hostnames")
    return hosts

@lru_cache(maxsize=1)
def _jwks() -> PyJWKClient:
    return PyJWKClient(_required("OIDC_JWKS_URL"), timeout=5, cache_keys=True)

def _verified_identity(request: Request) -> tuple[str, frozenset[str]]:
    authorization = request.headers.get("authorization", "")
    scheme, separator, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not separator or not token or len(token) > MAX_TOKEN_CHARS:
        raise PermissionError("Invalid bearer credentials.")
    claims = jwt.decode(
        token, _jwks().get_signing_key_from_jwt(token).key,
        algorithms=["RS256", "ES256"],
        audience=_required("OIDC_AUDIENCE"),
        issuer=_required("OIDC_ISSUER"),
        options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        leeway=30,
    )
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 200:
        raise PermissionError("Invalid bearer credentials.")
    claim_name = os.getenv("OIDC_GROUPS_CLAIM", "groups").strip()
    if not claim_name:
        raise RuntimeError("OIDC_GROUPS_CLAIM must not be empty")
    raw_groups = claims.get(claim_name)
    if isinstance(raw_groups, str):
        groups = [raw_groups]
    elif isinstance(raw_groups, list) and all(isinstance(x, str) for x in raw_groups):
        groups = raw_groups
    else:
        raise PermissionError("Invalid bearer credentials.")
    accepted = frozenset(x for x in groups if x)
    if not _allowed_groups().intersection(accepted):
        raise PermissionError("Caller is not authorized.")
    return subject.strip(), accepted

async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})

async def readiness(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ready"})

async def _read_limited_body(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            size = int(declared)
        except ValueError as exc:
            raise ValueError("Invalid content length.") from exc
        if size < 0 or size > MAX_BODY_BYTES:
            raise OverflowError("Request body is too large.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY_BYTES:
            raise OverflowError("Request body is too large.")
        body.extend(chunk)
    return bytes(body)

async def chat(request: Request) -> JSONResponse:
    try:
        user_id, _groups = _verified_identity(request)
    except PermissionError:
        return JSONResponse({"error": "Unauthorized."}, status_code=401)
    except (jwt.PyJWTError, RuntimeError, OSError, ValueError):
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
    if not isinstance(question, str) or not question.strip() or len(question) > 4000:
        return JSONResponse({"error": "message must be 1 to 4000 characters."}, status_code=400)
    try:
        from src.graph import get_service_graph
        graph = await get_service_graph(user_id)
        result = await graph.ainvoke(
            {"messages": [("user", question.strip())]},
            {"configurable": {"thread_id": user_id}},
        )
        return JSONResponse({"answer": result["messages"][-1].content, "sources": result.get("context", "")})
    except Exception:
        return JSONResponse({"error": "Request could not be completed."}, status_code=503)

async def startup() -> None:
    _required("OIDC_ISSUER")
    _required("OIDC_AUDIENCE")
    _required("OIDC_JWKS_URL")
    _allowed_groups()
    _allowed_hosts()

@asynccontextmanager
async def lifespan(_: Starlette):
    await startup()
    yield
    from src.graph import close_service_graphs
    await close_service_graphs()

app = Starlette(
    routes=[
        Route("/healthz", health, methods=["GET"]),
        Route("/readyz", readiness, methods=["GET"]),
        Route("/api/chat", chat, methods=["POST"]),
    ],
    lifespan=lifespan,
    middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=_allowed_hosts())],
)
