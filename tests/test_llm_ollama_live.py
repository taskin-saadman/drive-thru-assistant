"""Live test against the local Ollama model. Opt-in: `uv run pytest -m ollama`."""

import httpx
import pytest

from drivethru.llm import Message, OllamaClient
from drivethru.llm.__main__ import DEFAULT_PROMPT, DEMO_ADD_ITEM, SYSTEM_PROMPT
from drivethru.llm.ollama import DEFAULT_BASE_URL, DEFAULT_MODEL

pytestmark = pytest.mark.ollama


@pytest.fixture
def client():
    try:
        tags = httpx.get(f"{DEFAULT_BASE_URL}/api/tags", timeout=2).json()
    except httpx.HTTPError:
        pytest.skip(f"Ollama is not reachable at {DEFAULT_BASE_URL}")
    if DEFAULT_MODEL not in {m.get("name") for m in tags.get("models", [])}:
        pytest.skip(f"model {DEFAULT_MODEL} is not pulled")
    with OllamaClient(options={"temperature": 0}) as c:
        yield c


def test_model_returns_add_item_tool_call(client):
    response = client.chat(
        [Message("system", SYSTEM_PROMPT), Message("user", DEFAULT_PROMPT)],
        tools=[DEMO_ADD_ITEM],
    )

    assert [c.name for c in response.tool_calls] == ["add_item"]
    args = response.tool_calls[0].arguments
    assert "fries" in str(args.get("item_id", "")).lower()
    assert args.get("quantity") == 2
