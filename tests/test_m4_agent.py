from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from src.m4_agent import (
    TokenAccountingError,
    estimate_tokens,
    invoke_with_budget,
    reported_tokens,
)


class FakeBudget:
    def __init__(self):
        self.reservations = []
        self.settlements = []

    def reserve(self, user_id, org_id, *, daily_budget, reserved_tokens):
        self.reservations.append((user_id, org_id, daily_budget, reserved_tokens))
        return "reservation-1"

    def settle(self, user_id, org_id, reservation_id, *, actual_tokens):
        self.settlements.append((user_id, org_id, reservation_id, actual_tokens))


class FakeModel:
    def __init__(self, response=None, error=None, delay=0):
        self.response = response
        self.error = error
        self.delay = delay
        self.calls = 0

    async def ainvoke(self, messages):
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return self.response


def test_reported_tokens_supports_langchain_usage_metadata():
    response = SimpleNamespace(usage_metadata={
        "input_tokens": 12, "output_tokens": 7, "total_tokens": 19,
    })
    assert reported_tokens(response) == 19


def test_reported_tokens_supports_openai_response_metadata():
    response = SimpleNamespace(response_metadata={
        "token_usage": {"prompt_tokens": 21, "completion_tokens": 9},
    })
    assert reported_tokens(response) == 30


def test_estimate_tokens_is_positive_and_includes_response():
    response = SimpleNamespace(content="answer")
    assert estimate_tokens(["question"], response) >= 1


@pytest.mark.asyncio
async def test_success_reserves_before_call_and_settles_actual_usage():
    budget = FakeBudget()
    model = FakeModel(SimpleNamespace(
        content="answer",
        usage_metadata={"input_tokens": 100, "output_tokens": 25, "total_tokens": 125},
    ))
    result = await invoke_with_budget(
        model, ["question"], budget, user_id="user-1", org_id="org-1",
        daily_budget=10000, reserved_tokens=1000,
    )
    assert result.content == "answer"
    assert budget.reservations == [("user-1", "org-1", 10000, 1000)]
    assert budget.settlements == [("user-1", "org-1", "reservation-1", 125)]


@pytest.mark.asyncio
async def test_provider_error_settles_full_reservation():
    budget = FakeBudget()
    model = FakeModel(error=RuntimeError("provider unavailable"))
    with pytest.raises(RuntimeError, match="provider unavailable"):
        await invoke_with_budget(
            model, ["question"], budget, user_id="user-1", org_id="org-1",
            daily_budget=10000, reserved_tokens=1000,
        )
    assert budget.settlements == [("user-1", "org-1", "reservation-1", 1000)]


@pytest.mark.asyncio
async def test_timeout_settles_full_reservation():
    budget = FakeBudget()
    model = FakeModel(delay=0.05)
    with pytest.raises(asyncio.TimeoutError):
        await invoke_with_budget(
            model, ["question"], budget, user_id="user-1", org_id="org-1",
            daily_budget=10000, reserved_tokens=1000, timeout_seconds=0.01,
        )
    assert budget.settlements == [("user-1", "org-1", "reservation-1", 1000)]


@pytest.mark.asyncio
async def test_usage_over_reservation_is_rejected_and_full_reservation_settled():
    budget = FakeBudget()
    model = FakeModel(SimpleNamespace(
        content="answer",
        usage_metadata={"total_tokens": 1001},
    ))
    with pytest.raises(TokenAccountingError):
        await invoke_with_budget(
            model, ["question"], budget, user_id="user-1", org_id="org-1",
            daily_budget=10000, reserved_tokens=1000,
        )
    assert budget.settlements == [("user-1", "org-1", "reservation-1", 1000)]


@pytest.mark.asyncio
async def test_invalid_budget_does_not_reserve_or_invoke_model():
    budget = FakeBudget()
    model = FakeModel(SimpleNamespace(content="answer"))
    with pytest.raises(ValueError):
        await invoke_with_budget(
            model, ["question"], budget, user_id="user-1", org_id="org-1",
            daily_budget=1000, reserved_tokens=1001,
        )
    assert budget.reservations == []
    assert model.calls == 0
