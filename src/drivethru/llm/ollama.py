"""`LLMClient` adapter for a local Ollama server (`/api/chat`)."""
import json
from collections.abc import Sequence
from typing import Any, Self

import httpx  # plain HTTP that also fits llama.cpp's server; MockTransport fakes Ollama in tests

from drivethru.llm.client import LLMError
from drivethru.llm.types import ChatResponse, Message, ToolCall, ToolSpec

DEFAULT_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen3.5:4b"  # D9
# The settings the agent was tested with in M4. With Ollama's default sampling the
# model sometimes ignores a clear order (2 of 14 tries at "Can I get a Big Mac").
LLM_OPTIONS = {"temperature": 0, "seed": 0}


class OllamaClient:
    """Chat with an Ollama model, non-streaming, with thinking disabled (D9).
    Disabled thinking for faster responses (time to first token)"""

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
        self._http = httpx.Client(base_url=base_url, timeout=timeout, transport=transport) #creates an HTTP client to make requests

    def close(self) -> None:
        '''
        Close the underlying HTTP client.
        '''
        self._http.close() 

    '''
    the context manager methods allow the client to be used in a `with` statement, automatically closing the HTTP client when done. Here, the context manager is the `OllamaClient` class itself, which manages the lifecycle of the HTTP client.
    '''
    
    def __enter__(self) -> Self:
        '''
        Enter the context manager, returning self.
        '''
        return self

    def __exit__(self, *exc_info: object) -> None:
        '''
        Exit the context manager, closing the underlying HTTP client.
        '''
        self.close()

    def chat(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec] = ()
    ) -> ChatResponse:
        """
        LLMClient method to send a chat request to the Ollama server (using structural subtyping). Calls _response_from_wire to convert the response from Ollama's JSON format to a ChatResponse object. 
        """
        #payload means the data sent to the server in the request body
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [_message_to_wire(m) for m in messages],
            "stream": False, #since client is non-streaming
            "think": False, # D9: always disabled, not configurable
        }
        if tools: #if tools are used, convert them to wire format and add to payload
            payload["tools"] = [_tool_to_wire(t) for t in tools]
        if self.options: #if additional options are provided, add them to the payload
            payload["options"] = self.options

        try:
            #send POST request to the Ollama server's /api/chat endpoint with the payload as JSON 
            response = self._http.post("/api/chat", json=payload)
        except httpx.ConnectError as e:
            raise LLMError(
                f"cannot reach Ollama at {self.base_url}; is `ollama serve` running?"
            ) from e #chain the original exception to provide more context about the error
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
            #parse the response body as JSON and convert it to a ChatResponse object
            body = response.json()
        except ValueError as e:
            raise LLMError("Ollama returned a non-JSON response") from e
        return _response_from_wire(body)


'''
INTERNAL HELPERS TO CONVERT BETWEEN OUR TYPES AND OLLAMA'S JSON FORMAT
wire format refers to the JSON structure used by the Ollama server for requests and responses. These helper functions convert between our internal types (Message, ToolSpec, ToolCall, ChatResponse) and the wire format expected by Ollama.
'''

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
