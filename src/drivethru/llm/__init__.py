"""LLM access behind a backend-agnostic interface."""

from drivethru.llm.client import LLMClient, LLMError
from drivethru.llm.ollama import LLM_OPTIONS, OllamaClient
from drivethru.llm.types import ChatResponse, Message, ToolCall, ToolSpec

__all__ = [
    "LLM_OPTIONS",
    "ChatResponse",
    "LLMClient",
    "LLMError",
    "Message",
    "OllamaClient",
    "ToolCall",
    "ToolSpec",
]
