"""M4 versioned chat and explicit pending-action confirmation handlers."""
from __future__ import annotations

import asyncio
import os

from starlette.requests import Request as StarletteRequest
from starlette.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from src.m3_services import GlobalTokenBudgetService, ServiceError
from src.m4_agent import (
    M4ConversationStore,
    PendingTicketActionService,
    answer_conversation,
    retrieve_published_for_org,
)


_M4_REQUEST_SLOTS = asyncio.Semaphore(8)


async def add_conversation_message(request: StarletteRequest) -> JSONResponse:
    from src import m3_api
    from src.model_provider import create_chat_model
    from src.m5_api import knowledge
    from src.m5_knowledge import retrieve_hybrid_for_org

    request_id = m3_api._request_id(request)
    try:
        user_id = await run_in_threadpool(m3_api._verified_subject, request)
        org_id = m3_api._org_id(request)
        conversation_id = m3_api._path_uuid(
            request, "conversation_id", "Conversation not found."
        )
        payload = await m3_api._payload(request, m3_api.MessageCreate)
        idempotency_key = request.headers.get("idempotency-key", "")
        pool = m3_api._pool()
        try:
            daily_budget = int(os.getenv("DAILY_TOKEN_BUDGET", "0"))
        except ValueError as error:
            raise ServiceError(
                "configuration_error", "DAILY_TOKEN_BUDGET must be a positive integer.", 503
            ) from error
        if daily_budget < 1:
            raise ServiceError(
                "configuration_error", "DAILY_TOKEN_BUDGET must be configured.", 503
            )

        if _M4_REQUEST_SLOTS.locked():
            raise ServiceError("service_busy", "Chat is busy. Retry shortly.", 429)
        async with _M4_REQUEST_SLOTS:
            result = await asyncio.wait_for(
                answer_conversation(
                    user_id=user_id,
                    org_id=org_id,
                    conversation_id=conversation_id,
                    content=payload.content,
                    idempotency_key=idempotency_key,
                    conversation_service=m3_api.conversations(),
                    conversation_store=M4ConversationStore(pool),
                    ticket_service=m3_api.services(),
                    model=create_chat_model(),
                    budget=GlobalTokenBudgetService(pool),
                    retrieve_for_org=lambda active_org, query, k: retrieve_hybrid_for_org(
                        pool, user_id, active_org, query,
                        knowledge().embedder.embed_query(query), k=min(k, 5),
                    ),
                    daily_budget=daily_budget,
                    pending_action_service=PendingTicketActionService(pool),
                    request_id=request_id,
                ),
                timeout=65.0,
            )
        return JSONResponse(result, status_code=201)
    except ServiceError as error:
        return m3_api._error(error, request_id)
    except asyncio.TimeoutError:
        return m3_api._error(
            ServiceError("model_timeout", "The assistant request timed out.", 504),
            request_id,
        )
    except Exception:
        return m3_api._error(
            ServiceError("internal_error", "Request could not be completed.", 503),
            request_id,
        )


async def confirm_pending_action(request: StarletteRequest) -> JSONResponse:
    from src import m3_api

    request_id = m3_api._request_id(request)
    try:
        user_id = await run_in_threadpool(m3_api._verified_subject, request)
        org_id = m3_api._org_id(request)
        action_id = m3_api._path_uuid(request, "action_id", "Pending action not found.")
        result = await run_in_threadpool(
            PendingTicketActionService(m3_api._pool()).confirm,
            user_id, org_id, action_id,
        )
        return JSONResponse(result, status_code=201)
    except ServiceError as error:
        return m3_api._error(error, request_id)
    except Exception:
        return m3_api._error(
            ServiceError("internal_error", "Request could not be completed.", 503),
            request_id,
        )
