"""M4 model-call lifecycle: bounded inference with persistent token accounting.

The budget service owns the database transaction and tenant identity. This
module deliberately receives the verified subject and organization from the
API layer; model/tool arguments never choose either identity.
"""
from __future__ import annotations

import asyncio
import math
from collections.abc import Sequence
from typing import Any


class TokenAccountingError(RuntimeError):
    """The model's reported usage cannot be safely reconciled to its reservation."""


def _message_text(messages: Sequence[Any]) -> str:
    parts: list[str] = []
    for message in messages:
        content = getattr(message, "content", message)
        if isinstance(content, str):
            parts.append(content)
        elif isinstance(content, list):
            parts.extend(
                str(item.get("text", "")) for item in content
                if isinstance(item, dict) and item.get("type") == "text"
            )
        else:
            parts.append(str(content))
    return "\n".join(parts)


def estimate_tokens(messages: Sequence[Any], response: Any | None = None) -> int:
    """Conservative fallback estimate when a provider omits usage metadata."""
    text = _message_text(messages)
    if response is not None:
        text += "\n" + str(getattr(response, "content", response))
    return max(1, math.ceil(len(text) / 3))


def reported_tokens(response: Any) -> int | None:
    """Read token counts from common LangChain provider response shapes."""
    usage = getattr(response, "usage_metadata", None)
    if isinstance(usage, dict):
        total = usage.get("total_tokens")
        if isinstance(total, int) and not isinstance(total, bool) and total >= 0:
            return total
        input_tokens = usage.get("input_tokens")
        output_tokens = usage.get("output_tokens")
        if all(isinstance(v, int) and not isinstance(v, bool) and v >= 0
               for v in (input_tokens, output_tokens)):
            return input_tokens + output_tokens

    metadata = getattr(response, "response_metadata", None)
    if isinstance(metadata, dict):
        usage = metadata.get("token_usage") or metadata.get("usage")
        if isinstance(usage, dict):
            total = usage.get("total_tokens")
            if isinstance(total, int) and not isinstance(total, bool) and total >= 0:
                return total
            prompt = usage.get("prompt_tokens", usage.get("input_tokens"))
            completion = usage.get("completion_tokens", usage.get("output_tokens"))
            if all(isinstance(v, int) and not isinstance(v, bool) and v >= 0
                   for v in (prompt, completion)):
                return prompt + completion
    return None


async def invoke_with_budget(
    model: Any,
    messages: Sequence[Any],
    budget: Any,
    *,
    user_id: Any,
    org_id: Any,
    daily_budget: int,
    reserved_tokens: int = 4096,
    timeout_seconds: float = 60.0,
) -> Any:
    """Reserve before inference and settle on every outcome.

    Failed, timed-out, or unaccountable provider calls consume the full
    reservation conservatively. A successful call settles actual provider
    usage, or a bounded fallback estimate if usage metadata is unavailable.
    """
    if isinstance(daily_budget, bool) or not isinstance(daily_budget, int) or daily_budget < 1:
        raise ValueError("daily_budget must be a positive integer")
    if isinstance(reserved_tokens, bool) or not isinstance(reserved_tokens, int):
        raise ValueError("reserved_tokens must be an integer")
    if not 1 <= reserved_tokens <= daily_budget:
        raise ValueError("reserved_tokens must be within the daily budget")
    if not isinstance(timeout_seconds, (int, float)) or not 0 < timeout_seconds <= 120:
        raise ValueError("timeout_seconds must be between 0 and 120")

    reservation_id = await asyncio.to_thread(
        budget.reserve, user_id, org_id,
        daily_budget=daily_budget, reserved_tokens=reserved_tokens,
    )
    settle_amount = reserved_tokens
    try:
        response = await asyncio.wait_for(
            model.ainvoke(list(messages)), timeout=float(timeout_seconds)
        )
        actual = reported_tokens(response)
        if actual is None:
            actual = estimate_tokens(messages, response)
        if actual > reserved_tokens:
            raise TokenAccountingError(
                "Model usage exceeded the configured token reservation."
            )
        settle_amount = actual
        return response
    finally:
        # Always settle, including provider errors and timeouts. Charging the
        # reservation on failures is conservative and prevents free retries.
        await asyncio.to_thread(
            budget.settle, user_id, org_id, reservation_id,
            actual_tokens=settle_amount,
        )


def build_in_process_read_tools(ticket_service: Any, *, user_id: Any, org_id: Any) -> list[Any]:
    """Build read-only LangChain tools bound to verified server-side identity.

    The model cannot supply or override the user or organization identifiers.
    No MCP subprocess is started and no tool in this factory mutates a ticket.
    """
    from langchain_core.tools import tool

    @tool
    def list_my_tickets() -> str:
        """List the authenticated user's tickets in the active organization."""
        rows = ticket_service.list(user_id, org_id, limit=20, queue=False)
        return str(rows)

    @tool
    def get_my_ticket(number: int) -> str:
        """Read one ticket by its positive organization-local ticket number."""
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            return "Invalid ticket number."
        try:
            return str(ticket_service.get(user_id, org_id, number))
        except Exception as error:
            # Do not leak database/provider internals through a tool result.
            from src.m3_services import ServiceError
            if isinstance(error, ServiceError) and error.status == 404:
                return "Ticket not found."
            raise

    return [list_my_tickets, get_my_ticket]
