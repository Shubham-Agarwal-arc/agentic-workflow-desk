"""OIDC-protected HTTP service for private, configurable showcases."""
from __future__ import annotations

import json
import os
from functools import lru_cache

import jwt
from jwt import PyJWKClient
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} must be configured")
    return value


@lru_cache(maxsize=1)
def _jwks() -> PyJWKClient:
    return PyJWKClient(_required("OIDC_JWKS_URL"), timeout=5, cache_keys=True)


def _verified_identity(request: Request) -> tuple[str, set[str]]:
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token or len(token) > 8192:
        raise PermissionError("A valid bearer token is required.")
    issuer = _required("OIDC_ISSUER")
    audience = _required("OIDC_AUDIENCE")
    key = _jwks().get_signing_key_from_jwt(token).key
    claims = jwt.decode(
        token,
        key,
        algorithms=["RS256", "ES256"],
        audience=audience,
        issuer=issuer,
        options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        leeway=30,
    )
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject or len(subject) > 200:
        raise PermissionError("Token subject is invalid.")
    claim_name = os.getenv("OIDC_GROUPS_CLAIM", "groups")
    groups = claims.get(claim_name, [])
    if isinstance(groups, str):
        groups = [groups]
    if not isinstance(groups, list) or not all(isinstance(group, str) for group in groups):
        raise PermissionError("Token group claim is invalid.")
    allowed = {
        item.strip()
        for item in _required("ALLOWED_GROUPS").split(",")
        if item.strip()
    }
    if not allowed or not allowed.intersection(groups):
        raise PermissionError("Caller is not in an allowed group.")
    return subject, set(groups)


async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


async def chat(request: Request) -> JSONResponse:
    try:
        user_id, groups = _verified_identity(request)
    except (PermissionError, jwt.PyJWTError, RuntimeError, OSError) as error:
        return JSONResponse({"error": str(error)}, status_code=401 if isinstance(error, PermissionError) else 503)
    try:
        body = await request.body()
        if len(body) > 8192:
            return JSONResponse({"error": "Request is too large."}, status_code=413)
        payload = json.loads(body)
        question = payload.get("message") if isinstance(payload, dict) else None
        if not isinstance(question, str) or not question.strip() or len(question) > 4000:
            return JSONResponse({"error": "message must be 1 to 4000 characters."}, status_code=400)
        from src.graph import build_graph

        graph = await build_graph(user_id=user_id)
        result = await graph.ainvoke(
            {"messages": [("user", question.strip())]},
            {"configurable": {"thread_id": user_id}},
        )
        answer = result["messages"][-1].content
        return JSONResponse({"answer": answer, "sources": result.get("context", "")})
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JSONResponse({"error": "Request body must be valid JSON."}, status_code=400)
    except Exception:
        return JSONResponse({"error": "Request could not be completed."}, status_code=503)


async def startup() -> None:
    # Fail at startup rather than expose an accidentally open service.
    for key in ("OIDC_ISSUER", "OIDC_AUDIENCE", "OIDC_JWKS_URL", "ALLOWED_GROUPS"):
        _required(key)
    if not _required("ALLOWED_GROUPS").split(","):
        raise RuntimeError("ALLOWED_GROUPS must contain at least one group")


app = Starlette(
    routes=[Route("/healthz", health, methods=["GET"]), Route("/api/chat", chat, methods=["POST"])],
    on_startup=[startup],
    middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=os.getenv("ALLOWED_HOSTS", "").split(",") or ["localhost"])],
)
