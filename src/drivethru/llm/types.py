"""Backend-neutral chat types shared by every `LLMClient` implementation."""

from dataclasses import dataclass, field
from typing import Any, Literal

Role = Literal["system", "user", "assistant", "tool"]


@dataclass(frozen=True)
class ToolSpec:
    """Specification of a tool the model may call. `parameters` is a JSON Schema object.
    Example tools for a drive-thru assistant: add_item, remove_item, update_item, etc.
    """

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """A tool call requested by the model, with arguments already decoded."""

    name: str
    arguments: dict[str, Any]
    id: str | None = None


@dataclass(frozen=True)
class Message:
    """One chat message.

    Assistant messages may carry `tool_calls`; tool-result messages
    (`role="tool"`) set `tool_name` to the tool that produced `content`
    and `tool_call_id` to the `ToolCall.id` they answer, so backends that
    match results by id (llama.cpp's OpenAI-style server) can pair them
    when one reply holds several calls.
    """

    role: Role
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = field(default=())
    tool_name: str | None = None
    tool_call_id: str | None = None


@dataclass(frozen=True)
class ChatResponse:
    """The model's reply: text, tool calls, or both."""

    content: str
    tool_calls: tuple[ToolCall, ...] = field(default=())
