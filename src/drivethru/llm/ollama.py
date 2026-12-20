"""`LLMClient` adapter for a local Ollama server (`/api/chat`)."""

import json
from collections.abc import Sequence
from typing import Any, Self

import httpx

from drivethru.llm.client import LLMError
from drivethru.llm.types import ChatResponse, Message, ToolCall, ToolSpec

DEFAULT_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen3.5:4b"  # D9


class OllamaClient:
    """Chat with an Ollama model, non-streaming, with thinking disabled (D9)."""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_MODEL,
        timeout: float = 120.0,
        options: dict[str, Any] | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url
        self.model = model
        self.options = options
        self._http = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def chat(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec] = ()
    ) -> ChatResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [_message_to_wire(m) for m in messages],
            "stream": False,
            # D9: always disabled, not configurable.
            "think": False,
        }
        if tools:
            payload["tools"] = [_tool_to_wire(t) for t in tools]
        if self.options:
            payload["options"] = self.options

        try:
            response = self._http.post("/api/chat", json=payload)
        except httpx.ConnectError as e:
            raise LLMError(
                f"cannot reach Ollama at {self.base_url}; is `ollama serve` running?"
            ) from e
        except httpx.TimeoutException as e:
            raise LLMError(f"Ollama request timed out ({self.base_url})") from e
        except httpx.HTTPError as e:
            raise LLMError(f"Ollama request failed: {e}") from e

        if response.status_code == 404:
            raise LLMError(
                f"model {self.model!r} not found on Ollama; "
                f"run `ollama pull {self.model}` ({_error_text(response)})"
            )
        if response.is_error:
            raise LLMError(
                f"Ollama returned HTTP {response.status_code}: {_error_text(response)}"
            )

        try:
            body = response.json()
        except ValueError as e:
            raise LLMError("Ollama returned a non-JSON response") from e
        return _response_from_wire(body)


def _tool_to_wire(tool: ToolSpec) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
        },
    }


def _message_to_wire(message: Message) -> dict[str, Any]:
    wire: dict[str, Any] = {"role": message.role, "content": message.content}
    if message.tool_calls:
        wire["tool_calls"] = [_tool_call_to_wire(c) for c in message.tool_calls]
    if message.tool_name is not None:
        wire["tool_name"] = message.tool_name
    if message.tool_call_id is not None:
        wire["tool_call_id"] = message.tool_call_id
    return wire


def _tool_call_to_wire(call: ToolCall) -> dict[str, Any]:
    wire: dict[str, Any] = {"function": {"name": call.name, "arguments": call.arguments}}
    if call.id is not None:
        wire["id"] = call.id
    return wire


def _response_from_wire(body: Any) -> ChatResponse:
    if not isinstance(body, dict) or not isinstance(body.get("message"), dict):
        raise LLMError("Ollama response has no 'message' object")
    message = body["message"]
    calls = tuple(_tool_call_from_wire(c) for c in message.get("tool_calls") or ())
    return ChatResponse(content=message.get("content") or "", tool_calls=calls)


def _tool_call_from_wire(call: Any) -> ToolCall:
    function = call.get("function") if isinstance(call, dict) else None
    if not isinstance(function, dict) or not isinstance(function.get("name"), str):
        raise LLMError(f"malformed tool call from Ollama: {call!r}")

    arguments = function.get("arguments") or {}
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError as e:
            raise LLMError(
                f"tool call {function['name']!r} has invalid JSON arguments: {arguments!r}"
            ) from e
    if not isinstance(arguments, dict):
        raise LLMError(
            f"tool call {function['name']!r} arguments are not an object: {arguments!r}"
        )
    return ToolCall(name=function["name"], arguments=arguments, id=call.get("id"))


def _error_text(response: httpx.Response) -> str:
    try:
        error = response.json().get("error")
    except (ValueError, AttributeError):
        error = None
    return str(error) if error else response.text[:200]
