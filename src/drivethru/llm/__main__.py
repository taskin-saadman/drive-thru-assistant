"""Smoke test: ask the local model for a tool call (M1 done criterion).

    uv run python -m drivethru.llm [--host URL] [--model NAME] [--prompt TEXT]

Exits 0 if the model returned at least one tool call, 1 otherwise.
"""

import argparse
import json
import sys
import time

from drivethru.llm.client import LLMError
from drivethru.llm.ollama import DEFAULT_BASE_URL, DEFAULT_MODEL, OllamaClient
from drivethru.llm.types import Message, ToolSpec

# Demo tool only; the real cart tools arrive in M2.
DEMO_ADD_ITEM = ToolSpec(
    name="add_item",
    description="Add a menu item to the customer's order.",
    parameters={
        "type": "object",
        "properties": {
            "item_id": {"type": "string", "description": "Menu item identifier"},
            "size": {"type": "string", "enum": ["small", "medium", "large"]},
            "quantity": {"type": "integer", "minimum": 1},
        },
        "required": ["item_id", "quantity"],
    },
)

SYSTEM_PROMPT = (
    "You are a friendly drive-thru order taking assistant. When the customer asks for an item, "
    "call add_item. Never state prices."
)

DEFAULT_PROMPT = "Add two large fries to my order" #for the sake of smoke testing
#smoke test: a quick test to check if the basic functionality of the system is working as expected. In this case, it checks if the model can handle a simple prompt and return a tool call.


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m drivethru.llm", description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=DEFAULT_BASE_URL, help=f"Ollama URL (default {DEFAULT_BASE_URL})")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"model name (default {DEFAULT_MODEL})")
    parser.add_argument("--prompt", default=DEFAULT_PROMPT, help="customer utterance")
    args = parser.parse_args(argv)

    messages = [Message("system", SYSTEM_PROMPT), Message("user", args.prompt)]
    print(f"{args.model} @ {args.host}\n> {args.prompt}")

    start = time.perf_counter()
    try:
        with OllamaClient(base_url=args.host, model=args.model) as client:
            response = client.chat(messages, tools=[DEMO_ADD_ITEM])
    except LLMError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    elapsed = time.perf_counter() - start

    for call in response.tool_calls:
        print(f"tool call: {call.name}({json.dumps(call.arguments)})")
    if response.content:
        print(f"text: {response.content}")
    print(f"({elapsed:.1f}s)")

    if not response.tool_calls:
        print("error: the model returned no tool call", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
