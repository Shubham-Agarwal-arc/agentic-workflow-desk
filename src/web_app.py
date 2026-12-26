"""OIDC-authenticated HTTP entry point for the helpdesk service."""
from __future__ import annotations
import asyncio, json, os
from contextlib import asynccontextmanager
from functools import lru_cache
from urllib.request import urlopen
import jwt
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError, PyJWKClientError
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

MAX_BODY_BYTES=8192
MAX_TOKEN_CHARS=8192
MAX_MESSAGE_CHARS=4000
MAX_CONCURRENT_REQUESTS=8
REQUEST_TIMEOUT_SECONDS=120
_request_slots=asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)

def _required(name: str) -> str:
    value=os.getenv(name,"").strip()
    if not value: raise RuntimeError(f"{name} must be configured")
    return value

def _allowed_groups() -> frozenset[str]:
    groups=frozenset(x.strip() for x in _required("ALLOWED_GROUPS").split(",") if x.strip())
    if not groups: raise RuntimeError("ALLOWED_GROUPS must contain a non-empty group")
    return groups

def _allowed_hosts() -> list[str]:
    hosts=[x.strip() for x in os.getenv("ALLOWED_HOSTS","localhost").split(",") if x.strip()]
    if not hosts or "*" in hosts: raise RuntimeError("ALLOWED_HOSTS must contain explicit hostnames")
    return hosts

def _validate_oidc_configuration() -> None:
    issuer=_required("OIDC_ISSUER"); jwks=_required("OIDC_JWKS_URL"); _required("OIDC_AUDIENCE")
    _allowed_groups(); _allowed_hosts()
    dev=os.getenv("ENVIRONMENT","production").lower()=="development"
    if not dev and (not issuer.startswith("https://") or not jwks.startswith("https://")):
        raise RuntimeError("OIDC issuer and JWKS URL must use HTTPS outside development")
    if dev and (not issuer.startswith(("https://","http://")) or not jwks.startswith(("https://","http://"))):
        raise RuntimeError("OIDC issuer and JWKS URL must be absolute HTTP(S) URLs")
    if not os.getenv("OIDC_GROUPS_CLAIM","groups").strip(): raise RuntimeError("OIDC_GROUPS_CLAIM must not be empty")

@lru_cache(maxsize=1)
def _jwks() -> PyJWKClient:
    return PyJWKClient(_required("OIDC_JWKS_URL"),timeout=5,cache_keys=True)

def _verified_identity(request: Request) -> tuple[str,frozenset[str]]:
    scheme,sep,token=request.headers.get("authorization","").partition(" ")
    if scheme.lower()!="bearer" or not sep or not token or len(token)>MAX_TOKEN_CHARS: raise PermissionError("Invalid bearer credentials")
    claims=jwt.decode(token,_jwks().get_signing_key_from_jwt(token).key,algorithms=["RS256","ES256"],
        audience=_required("OIDC_AUDIENCE"),issuer=_required("OIDC_ISSUER"),
        options={"require":["exp","iat","iss","aud","sub"]},leeway=30)
    sub=claims.get("sub")
    if not isinstance(sub,str) or not sub.strip() or len(sub)>200: raise PermissionError("Invalid bearer credentials")
    raw=claims.get(os.getenv("OIDC_GROUPS_CLAIM","groups").strip())
    if isinstance(raw,str): groups=[raw]
    elif isinstance(raw,list) and all(isinstance(x,str) for x in raw): groups=raw
    else: raise PermissionError("Invalid bearer credentials")
    accepted=frozenset(x for x in groups if x)
    if not _allowed_groups().intersection(accepted): raise PermissionError("Caller is not authorized")
    return sub.strip(),accepted

async def health(_: Request) -> JSONResponse: return JSONResponse({"status":"ok"})

def _dependency_probe() -> None:
    from src import db
    base=os.getenv("OLLAMA_BASE_URL","http://localhost:11434").rstrip("/")
    with urlopen(base+"/api/tags",timeout=3): pass
    if os.getenv("TICKET_STORAGE_BACKEND","sqlite").strip().lower() == "firestore":
        repository = db._firestore_repository()
        repository.client.collection("_system").document("_health").get(timeout=3)
    else:
        with db.conn(): pass

async def readiness(_: Request) -> JSONResponse:
    try: await asyncio.wait_for(asyncio.to_thread(_dependency_probe),timeout=5)
    except Exception: return JSONResponse({"status":"not_ready"},status_code=503)
    return JSONResponse({"status":"ready"})

async def _read_limited_body(request: Request) -> bytes:
    declared=request.headers.get("content-length")
    if declared is not None:
        try: size=int(declared)
        except ValueError as exc: raise ValueError("Invalid content length") from exc
        if size<0 or size>MAX_BODY_BYTES: raise OverflowError("Request body too large")
    body=bytearray()
    async for chunk in request.stream():
        if len(body)+len(chunk)>MAX_BODY_BYTES: raise OverflowError("Request body too large")
        body.extend(chunk)
    return bytes(body)

async def chat(request: Request) -> JSONResponse:
    try: user_id,_=await asyncio.to_thread(_verified_identity,request)
    except (PermissionError,InvalidTokenError): return JSONResponse({"error":"Unauthorized."},status_code=401)
    except (PyJWKClientError,OSError,RuntimeError,ValueError): return JSONResponse({"error":"Authentication service unavailable."},status_code=503)
    try: body=await _read_limited_body(request)
    except OverflowError: return JSONResponse({"error":"Request is too large."},status_code=413)
    except ValueError: return JSONResponse({"error":"Invalid request."},status_code=400)
    try: payload=json.loads(body)
    except (json.JSONDecodeError,UnicodeDecodeError): return JSONResponse({"error":"Request body must be valid JSON."},status_code=400)
    question=payload.get("message") if isinstance(payload,dict) else None
    if not isinstance(question,str) or not question.strip() or len(question)>MAX_MESSAGE_CHARS:
        return JSONResponse({"error":"message must be 1 to 4000 characters."},status_code=400)
    if _request_slots.locked(): return JSONResponse({"error":"Service is busy. Retry shortly."},status_code=429)
    try:
        async with _request_slots:
            from src.graph import get_service_graph
            graph=await get_service_graph(user_id)
            result=await asyncio.wait_for(graph.ainvoke({"messages":[("user",question.strip())]}),timeout=REQUEST_TIMEOUT_SECONDS)
        answer=result["messages"][-1].content
        return JSONResponse({"answer":answer if isinstance(answer,str) else str(answer),"sources":result.get("context","")})
    except asyncio.TimeoutError: return JSONResponse({"error":"Request timed out. Retry shortly."},status_code=504)
    except Exception: return JSONResponse({"error":"Request could not be completed."},status_code=503)

async def startup() -> None: _validate_oidc_configuration()

@asynccontextmanager
async def lifespan(_: Starlette):
    await startup()
    yield
    from src.graph import close_service_graphs
    await close_service_graphs()

app=Starlette(routes=[Route("/healthz",health,methods=["GET"]),Route("/readyz",readiness,methods=["GET"]),
    Route("/api/chat",chat,methods=["POST"])],lifespan=lifespan,
    middleware=[Middleware(TrustedHostMiddleware,allowed_hosts=_allowed_hosts())])
