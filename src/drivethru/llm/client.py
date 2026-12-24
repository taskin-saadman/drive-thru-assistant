"""The `LLMClient` interface; adapters (Ollama now, llama.cpp later) implement it."""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from drivethru.llm.types import ChatResponse, Message, ToolSpec


class LLMError(Exception):
    """Any failure talking to the model backend, whichever backend it is."""


@runtime_checkable #helps isinstance() checks in tests (dynamic checking)
class LLMClient(Protocol): #classes that implement this protocol must implement the methods defined in it to be considered instances of the protocol
    """A non-streaming chat model that can request tool calls."""

    def chat(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec] = ()
    ) -> ChatResponse:
        """Send the conversation and return the model's next message.

        Raises `LLMError` on any backend failure.
        """
        ...
