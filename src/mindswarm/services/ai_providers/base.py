from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mindswarm.services.ai_execution.ai_config import AIExecutionConfig


class AIStreamChunk:
    def __init__(
        self,
        delta_content: str | None = None,
        delta_tool_call_part: Any | None = None,
        finish_reason: str | None = None,
        delta_reasoning: str | None = None,
        usage: dict[str, int] | None = None,
    ):
        self.delta_content = delta_content
        self.delta_tool_call_part = delta_tool_call_part
        self.finish_reason = finish_reason
        self.delta_reasoning = delta_reasoning  # New field for reasoning tokens
        self.usage = usage  # Token usage data (usually sent with the final chunk)
        # May need chunk index or ID if multiple tool calls can be streamed interleaved.

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, AIStreamChunk):
            return False
        return (
            self.delta_content == other.delta_content
            and self.delta_reasoning == other.delta_reasoning
            and self.delta_tool_call_part == other.delta_tool_call_part
            and self.finish_reason == other.finish_reason
        )

    def __repr__(self) -> str:
        parts = []
        if self.delta_content:
            parts.append(f"content={self.delta_content!r}")
        if self.delta_reasoning:
            parts.append(f"reasoning={self.delta_reasoning!r}")
        if self.delta_tool_call_part:
            parts.append("tool_call=...")
        if self.finish_reason:
            parts.append(f"finish={self.finish_reason!r}")
        return f"AIStreamChunk({', '.join(parts)})"


class AIService(ABC):
    """Base class for AI service providers.

    Each provider should accept an AIExecutionConfig in their constructor
    and implement the required methods.
    """

    def __init__(self, config: "AIExecutionConfig"):
        """Initialize with execution configuration.

        Args:
            config: AI execution configuration containing model, credentials, etc.
        """
        self.config = config

    @abstractmethod
    async def stream_chat_completion(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        **kwargs: Any,  # For model-specific params like temperature, max_tokens
    ) -> AsyncGenerator[AIStreamChunk, None]:
        """Stream chat completion with tools support."""
        raise NotImplementedError
        yield  # type: ignore[unreachable]
