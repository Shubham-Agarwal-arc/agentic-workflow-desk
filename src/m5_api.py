"""M5 versioned knowledge API handlers; identity is always server verified."""
from __future__ import annotations

from functools import lru_cache
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request as StarletteRequest
from starlette.responses import JSONResponse

from src.m3_services import ServiceError
from src.m5_knowledge import MAX_DOCUMENT_BYTES, KnowledgeBaseService


class KnowledgeDocumentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=240)
    content: str = Field(min_length=1, max_length=1_048_576)

    @field_validator("title", "content")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class KnowledgeVersionAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1)


@lru_cache(maxsize=1)
def knowledge() -> KnowledgeBaseService:
    from src import m3_api
    from src.ingest import get_onnx_embeddings
    return KnowledgeBaseService(m3_api._pool(), get_onnx_embeddings())


def close_knowledge() -> None:
    knowledge.cache_clear()


def _error(error: ServiceError, request_id: str) -> JSONResponse:
    from src import m3_api
    return m3_api._error(error, request_id)


async def create_document(request: StarletteRequest) -> JSONResponse:
    from src import m3_api
    request_id = m3_api._request_id(request)
    try:
        user_id = await run_in_threadpool(m3_api._verified_subject, request)
        org_id = m3_api._org_id(request)
        payload = await m3_api._payload(request, KnowledgeDocumentCreate, max_bytes=(MAX_DOCUMENT_BYTES * 6) + 4096)
        result = await run_in_threadpool(
            knowledge().create_document, user_id, org_id,
            title=payload.title, content=payload.content,
            idempotency_key=request.headers.get("idempotency-key", ""),
            request_id=request_id,
        )
        return JSONResponse(result, status_code=201)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 503), request_id)


async def list_documents(request: StarletteRequest) -> JSONResponse:
    from src import m3_api
    request_id = m3_api._request_id(request)
    try:
        user_id = await run_in_threadpool(m3_api._verified_subject, request)
        org_id = m3_api._org_id(request)
        limit = m3_api._page_limit(request)
        cursor_value = request.query_params.get("cursor")
        try:
            cursor = UUID(cursor_value) if cursor_value else None
        except (ValueError, TypeError):
            raise ServiceError("validation_error", "Invalid KB cursor.", 422)
        items = await run_in_threadpool(
            knowledge().list_documents, user_id, org_id, cursor=cursor, limit=limit
        )
        has_more = len(items) > limit
        visible = items[:limit]
        next_cursor = visible[-1]["id"] if has_more and visible else None
        return JSONResponse({"items": visible, "next_cursor": next_cursor})
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 503), request_id)


async def get_document(request: StarletteRequest) -> JSONResponse:
    from src import m3_api
    request_id = m3_api._request_id(request)
    try:
        user_id = await run_in_threadpool(m3_api._verified_subject, request)
        org_id = m3_api._org_id(request)
        document_id = m3_api._path_uuid(request, "document_id", "Knowledge document not found.")
        result = await run_in_threadpool(knowledge().get_document, user_id, org_id, document_id)
        return JSONResponse(result)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 503), request_id)


async def get_citation(request: StarletteRequest) -> JSONResponse:
    from src import m3_api
    request_id = m3_api._request_id(request)
    try:
        user_id = await run_in_threadpool(m3_api._verified_subject, request)
        org_id = m3_api._org_id(request)
        chunk_id = m3_api._path_uuid(request, "chunk_id", "Citation not found.")
        result = await run_in_threadpool(
            knowledge().get_citation, user_id, org_id, chunk_id
        )
        return JSONResponse(result)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 503), request_id)


async def update_document(request: StarletteRequest) -> JSONResponse:
    from src import m3_api
    request_id = m3_api._request_id(request)
    try:
        user_id = await run_in_threadpool(m3_api._verified_subject, request)
        org_id = m3_api._org_id(request)
        document_id = m3_api._path_uuid(request, "document_id", "Knowledge document not found.")
        payload = await m3_api._payload(request, KnowledgeDocumentCreate, max_bytes=(MAX_DOCUMENT_BYTES * 6) + 4096)
        result = await run_in_threadpool(
            knowledge().update_document, user_id, org_id, document_id,
            title=payload.title, content=payload.content,
            idempotency_key=request.headers.get("idempotency-key", ""),
            request_id=request_id,
        )
        return JSONResponse(result, status_code=201)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 503), request_id)


async def preview_document(request: StarletteRequest) -> JSONResponse:
    from src import m3_api
    request_id = m3_api._request_id(request)
    try:
        user_id = await run_in_threadpool(m3_api._verified_subject, request)
        org_id = m3_api._org_id(request)
        document_id = m3_api._path_uuid(request, "document_id", "Knowledge document not found.")
        version = int(request.path_params["version"])
        result = await run_in_threadpool(knowledge().preview, user_id, org_id, document_id, version)
        return JSONResponse(result)
    except (ValueError, TypeError):
        return _error(ServiceError("validation_error", "Invalid document version.", 422), request_id)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 503), request_id)


async def publish_document(request: StarletteRequest) -> JSONResponse:
    from src import m3_api
    request_id = m3_api._request_id(request)
    try:
        user_id = await run_in_threadpool(m3_api._verified_subject, request)
        org_id = m3_api._org_id(request)
        document_id = m3_api._path_uuid(request, "document_id", "Knowledge document not found.")
        payload = await m3_api._payload(request, KnowledgeVersionAction)
        result = await run_in_threadpool(
            knowledge().publish, user_id, org_id, document_id, payload.version,
            request_id=request_id,
        )
        return JSONResponse(result)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 503), request_id)


async def rollback_document(request: StarletteRequest) -> JSONResponse:
    from src import m3_api
    request_id = m3_api._request_id(request)
    try:
        user_id = await run_in_threadpool(m3_api._verified_subject, request)
        org_id = m3_api._org_id(request)
        document_id = m3_api._path_uuid(request, "document_id", "Knowledge document not found.")
        payload = await m3_api._payload(request, KnowledgeVersionAction)
        result = await run_in_threadpool(
            knowledge().rollback, user_id, org_id, document_id, payload.version,
            idempotency_key=request.headers.get("idempotency-key", ""),
            request_id=request_id,
        )
        return JSONResponse(result, status_code=201)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 503), request_id)


async def archive_document(request: StarletteRequest) -> JSONResponse:
    from src import m3_api
    request_id = m3_api._request_id(request)
    try:
        user_id = await run_in_threadpool(m3_api._verified_subject, request)
        org_id = m3_api._org_id(request)
        document_id = m3_api._path_uuid(request, "document_id", "Knowledge document not found.")
        await run_in_threadpool(
            knowledge().archive, user_id, org_id, document_id, request_id=request_id
        )
        return JSONResponse({"status": "archived"})
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 503), request_id)
