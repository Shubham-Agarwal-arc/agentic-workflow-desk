"""Interactive command-line entry point."""
from __future__ import annotations

import asyncio
import uuid

from src.graph import build_graph

MAX_USER_INPUT_LENGTH = 4000


async def run_cli() -> None:
    try:
        graph = await build_graph()
    except Exception:
        print(
            "Startup failed. Check Ollama, the local knowledge index, and "
            "trusted HELPDESK_USER configuration."
        )
        return
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    print("Agentic Workflow Desk. Type 'exit' to quit.")
    while True:
        try:
            question = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return
        if question.lower() in {"exit", "quit"}:
            print("Goodbye.")
            return
        if not question:
            continue
        if len(question) > MAX_USER_INPUT_LENGTH:
            print(f"agent> Please keep requests under {MAX_USER_INPUT_LENGTH} characters.")
            continue
        try:
            result = await graph.ainvoke(
                {"messages": [("user", question)]}, config=config
            )
            answer = result["messages"][-1].content
            print(f"agent> {answer}")
        except Exception:
            print(
                "agent> I couldn't complete that request. Check that Ollama and "
                "the local knowledge index are available, then try again."
            )


if __name__ == "__main__":
    asyncio.run(run_cli())
