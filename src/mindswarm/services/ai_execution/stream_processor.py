"""Stream Processing for AI Loop.

This module handles AI response stream processing including content accumulation,
reasoning extraction, tool call parsing, and response postprocessing.
"""

import re
from collections.abc import AsyncIterator, Callable
from typing import Any

from mindswarm.core.logging import get_logger
from mindswarm.services.ai_execution.tool_call_accumulator import ToolCallAccumulator
from mindswarm.services.ai_providers.base import AIStreamChunk

logger = get_logger(__name__)


class StreamProcessor:
    """Handles AI response stream processing and postprocessing."""

    def __init__(self) -> None:
        """Initialize the stream processor."""
        pass

    async def process_stream(
        self,
        stream: AsyncIterator[Any],
        on_stream_chunk: Callable[[str], Any] | None = None,
        response_format: dict[str, Any] | None = None,
        log_prefix: str = "",
    ) -> dict[str, Any]:
        """Process AI response stream and accumulate results.

        Args:
            stream: Async iterator of AI stream chunks
            on_stream_chunk: Optional callback for streaming chunks
            response_format: Optional structured output format
            log_prefix: Prefix for logging

        Returns:
            Dict containing accumulated response, tool calls, etc.
        """
        response_content = ""
        reasoning_content = ""
        tool_call_accumulator = ToolCallAccumulator()
        finish_reason = None
        usage = None

        try:
            async for chunk in stream:
                if not isinstance(chunk, AIStreamChunk):
                    logger.warning(f"{log_prefix}Unexpected chunk type: {type(chunk)}")
                    continue

                # Handle content chunks
                if chunk.delta_content:
                    response_content += chunk.delta_content
                    if on_stream_chunk:
                        try:
                            on_stream_chunk(chunk.delta_content)
                        except Exception as e:
                            logger.warning(
                                f"{log_prefix}Stream chunk callback error: {e}"
                            )

                # Handle reasoning chunks
                if chunk.delta_reasoning:
                    reasoning_content += chunk.delta_reasoning

                # Handle tool call chunks
                if chunk.delta_tool_call_part:
                    tool_call_accumulator.add_chunk(chunk.delta_tool_call_part)

                # Handle finish reason and usage
                if chunk.finish_reason:
                    finish_reason = chunk.finish_reason
                if chunk.usage:
                    usage = chunk.usage

            # Get final tool calls
            tool_calls = tool_call_accumulator.get_tool_calls()

            # Apply postprocessing if needed
            if self._should_apply_postprocessing(response_format, response_content):
                response_content = self._postprocess_response(response_content)

            return {
                "response": response_content,
                "reasoning": reasoning_content,
                "tool_calls": tool_calls,
                "finish_reason": finish_reason or "stop",
                "usage": usage,
            }

        except Exception as e:
            logger.error(f"{log_prefix}Error processing stream: {e}")
            return {
                "response": response_content,
                "reasoning": reasoning_content,
                "tool_calls": [],
                "finish_reason": "error",
                "error": str(e),
            }

    def _should_apply_postprocessing(
        self, response_format: dict[str, Any] | None, response_content: str
    ) -> bool:
        """Determine if response needs postprocessing.

        Args:
            response_format: Response format specification
            response_content: Raw response content

        Returns:
            True if postprocessing should be applied
        """
        if not response_format:
            return False

        # Check if response_format requests JSON and content has markdown wrappers
        if response_format.get("type") == "json_object":
            # Look for markdown code blocks around JSON
            if "```json" in response_content or "```" in response_content:
                return True

        return False

    def _postprocess_response(self, response_content: str) -> str:
        """Clean up response content by removing markdown wrappers.

        Args:
            response_content: Raw response content

        Returns:
            Cleaned response content
        """
        # Remove markdown code blocks that wrap JSON
        # Pattern: ```json\n{...}\n``` or ```{...}```
        cleaned = re.sub(
            r"^```(?:json)?\s*\n", "", response_content, flags=re.MULTILINE
        )
        cleaned = re.sub(r"\n```\s*$", "", cleaned, flags=re.MULTILINE)

        # Also handle inline code blocks
        cleaned = re.sub(r"^```|```$", "", cleaned.strip())

        return cleaned.strip()
