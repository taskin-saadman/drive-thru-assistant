"""Offline tests for OllamaClient; httpx.MockTransport stands in for Ollama."""

import inspect
import json

import httpx
import pytest

from drivethru.llm import (
    ChatResponse,
    LLMClient,
    LLMError,
    Message,
    OllamaClient,
    ToolCall,
    ToolSpec,
)

ADD_ITEM = ToolSpec(
    name="add_item",
    description="Add an item to the order",
    parameters={
        "type": "object",
        "properties": {"item_id": {"type": "string"}, "quantity": {"type": "integer"}},
        "required": ["item_id", "quantity"],
    },
)


def make_client(handler, **kwargs) -> OllamaClient:
    return OllamaClient(transport=httpx.MockTransport(handler), **kwargs)


def reply(message: dict, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json={"message": {"role": "assistant", **message}})


def test_ollama_client_conforms_to_llm_client_protocol():
    # isinstance only checks that `chat` exists; the signature comparison
    # catches drift in parameter names, defaults and annotations, which
    # CI would otherwise miss because it runs no type checker.
    assert isinstance(make_client(lambda r: reply({"content": "hi"})), LLMClient)
    assert inspect.signature(OllamaClient.chat) == inspect.signature(LLMClient.chat)


def test_request_always_disables_thinking_and_streaming():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return reply({"content": "ok"})

    make_client(handler, model="test-model").chat([Message("user", "hi")])

    assert seen["path"] == "/api/chat"
    assert seen["body"]["model"] == "test-model"
    assert seen["body"]["think"] is False
    assert seen["body"]["stream"] is False
    assert "tools" not in seen["body"]
    assert "options" not in seen["body"]


def test_request_serialises_tools_messages_and_options():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return reply({"content": "done"})

    messages = [
        Message("system", "You take orders."),
        Message("user", "Two fries"),
        Message(
            "assistant",
            tool_calls=(ToolCall("add_item", {"item_id": "fries", "quantity": 2}, id="c1"),),
        ),
        Message("tool", '{"ok": true}', tool_name="add_item", tool_call_id="c1"),
    ]
    make_client(handler, options={"temperature": 0}).chat(messages, tools=[ADD_ITEM])

    body = seen["body"]
    assert body["options"] == {"temperature": 0}
    assert body["tools"] == [
        {
            "type": "function",
            "function": {
                "name": "add_item",
                "description": "Add an item to the order",
                "parameters": ADD_ITEM.parameters,
            },
        }
    ]
    assert body["messages"] == [
        {"role": "system", "content": "You take orders."},
        {"role": "user", "content": "Two fries"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "c1",
                    "function": {"name": "add_item", "arguments": {"item_id": "fries", "quantity": 2}},
                }
            ],
        },
        {"role": "tool", "content": '{"ok": true}', "tool_name": "add_item", "tool_call_id": "c1"},
    ]


def test_request_omits_tool_call_ids_when_unset():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["messages"] = json.loads(request.content)["messages"]
        return reply({"content": "done"})

    messages = [
        Message("assistant", tool_calls=(ToolCall("add_item", {"item_id": "fries"}),)),
        Message("tool", "ok", tool_name="add_item"),
    ]
    make_client(handler).chat(messages)

    assert "id" not in seen["messages"][0]["tool_calls"][0]
    assert "tool_call_id" not in seen["messages"][1]


@pytest.mark.parametrize(
    "arguments",
    [{"item_id": "fries", "quantity": 2}, '{"item_id": "fries", "quantity": 2}'],
    ids=["dict", "json-string"],
)
def test_parses_tool_call_arguments(arguments):
    client = make_client(
        lambda r: reply(
            {
                "content": "",
                "tool_calls": [
                    {"id": "call_1", "function": {"name": "add_item", "arguments": arguments}}
                ],
            }
        )
    )

    response = client.chat([Message("user", "Two fries")], tools=[ADD_ITEM])

    assert response == ChatResponse(
        content="",
        tool_calls=(ToolCall("add_item", {"item_id": "fries", "quantity": 2}, id="call_1"),),
    )


def test_plain_text_reply_has_no_tool_calls():
    response = make_client(lambda r: reply({"content": "Anything else?"})).chat(
        [Message("user", "hi")]
    )
    assert response == ChatResponse("Anything else?", ())


def test_connection_error_raises_llm_error_with_hint():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(LLMError, match="ollama serve"):
        make_client(handler).chat([Message("user", "hi")])


def test_timeout_raises_llm_error():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LLMError, match="timed out"):
        make_client(handler).chat([Message("user", "hi")])


def test_missing_model_raises_llm_error_with_pull_hint():
    client = make_client(
        lambda r: httpx.Response(404, json={"error": "model 'nope' not found"}), model="nope"
    )
    with pytest.raises(LLMError, match="ollama pull nope"):
        client.chat([Message("user", "hi")])


def test_server_error_raises_llm_error_with_status_and_body():
    client = make_client(lambda r: httpx.Response(500, json={"error": "out of memory"}))
    with pytest.raises(LLMError, match="HTTP 500: out of memory"):
        client.chat([Message("user", "hi")])


@pytest.mark.parametrize(
    "message",
    [
        {"tool_calls": [{"function": {"name": "add_item", "arguments": "{not json"}}]},
        {"tool_calls": [{"function": {"name": "add_item", "arguments": "[1, 2]"}}]},
        {"tool_calls": [{"function": {"arguments": {}}}]},
    ],
    ids=["invalid-json", "non-object", "no-name"],
)
def test_malformed_tool_call_raises_llm_error(message):
    with pytest.raises(LLMError):
        make_client(lambda r: reply(message)).chat([Message("user", "hi")])


def test_response_without_message_raises_llm_error():
    with pytest.raises(LLMError, match="no 'message'"):
        make_client(lambda r: httpx.Response(200, json={"done": True})).chat(
            [Message("user", "hi")]
        )
