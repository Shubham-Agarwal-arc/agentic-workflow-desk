"""M7 lifecycle HTTP endpoints."""
from __future__ import annotations

from functools import lru_cache

from starlette.requests import Request as StarletteRequest
from starlette.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from src.m3_api import (
    _error, _org_id, _payload, _pool, _request_id, _verified_subject, StrictModel,
)
from src.m3_services import ServiceError
from src.m7_lifecycle import LifecycleService


class OrganizationDeletionRequest(StrictModel):
    confirmation_name: str


@lru_cache(maxsize=1)
def lifecycle() -> LifecycleService:
    return LifecycleService(_pool())


async def export_organization(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        result = await run_in_threadpool(
            lifecycle().export_organization, user_id, _org_id(request),
            request_id=request_id,
        )
        return JSONResponse(result)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def request_account_deletion(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        result = await run_in_threadpool(lifecycle().request_account_deletion, user_id)
        return JSONResponse(result, status_code=202)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def cancel_account_deletion(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        result = await run_in_threadpool(lifecycle().cancel_account_deletion, user_id)
        return JSONResponse(result)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def request_organization_deletion(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        payload = await _payload(request, OrganizationDeletionRequest)
        result = await run_in_threadpool(
            lifecycle().request_organization_deletion, user_id, _org_id(request),
            confirmation_name=payload.confirmation_name, request_id=request_id,
        )
        return JSONResponse(result, status_code=202)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)


async def cancel_organization_deletion(request: StarletteRequest) -> JSONResponse:
    request_id = _request_id(request)
    try:
        user_id = await run_in_threadpool(_verified_subject, request)
        result = await run_in_threadpool(
            lifecycle().cancel_organization_deletion, user_id, _org_id(request)
        )
        return JSONResponse(result)
    except ServiceError as error:
        return _error(error, request_id)
    except Exception:
        return _error(ServiceError("internal_error", "Request could not be completed.", 500), request_id)

def close_lifecycle() -> None:
    """Release the cached service wrapper before the shared M3 pool is closed."""
    lifecycle.cache_clear()
