"""Optional local-LLM evaluation; run with pytest -m llm."""
import asyncio
import json
import os
from pathlib import Path
import uuid

import pytest
from src.graph import build_graph

GOLDEN = json.loads((Path(__file__).parent / "golden.json").read_text(encoding="utf-8"))
BASELINE = Path(__file__).parent / "baseline.json"


@pytest.fixture(scope="module")
def graph():
    return asyncio.run(build_graph())


def run_case(graph, question):
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    result = asyncio.run(graph.ainvoke({"messages": [("user", question)]}, config))
    messages = result["messages"]
    tool_names = [
        call["name"]
        for message in messages
        for call in getattr(message, "tool_calls", [])
    ]
    return tool_names, str(messages[-1].content).lower()


def passes(case, tools, answer):
    if case.get("expect_tool") and case["expect_tool"] not in tools:
        return False
    if case.get("expect_no_tool") and tools:
        return False
    if any(word.lower() not in answer for word in case.get("expect_keywords", [])):
        return False
    if case.get("expect_keywords_any") and not any(
        word.lower() in answer for word in case["expect_keywords_any"]
    ):
        return False
    return True


@pytest.mark.llm
@pytest.mark.parametrize("case", GOLDEN, ids=lambda case: case["id"])
def test_golden_agent_case(graph, case):
    tools, answer = run_case(graph, case["q"])
    assert passes(case, tools, answer), f"tools={tools}; answer={answer[:300]}"


@pytest.mark.llm
def test_regression_against_recorded_baseline(graph):
    score = sum(passes(case, *run_case(graph, case["q"])) for case in GOLDEN) / len(GOLDEN)
    if not BASELINE.exists():
        candidate = f"{score:.3f}"
        pytest.skip(
            "No reviewed agent baseline is checked in. "
            f"Observed candidate pass rate: {candidate}; review it before recording."
        )
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))["pass_rate"]
    assert score >= baseline - 0.05, f"Regression: {score:.2f} < baseline {baseline:.2f}"
