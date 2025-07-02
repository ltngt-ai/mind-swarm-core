"""Message Management for AI Loop.

This module handles message storage, context validation, and atomic operations
for the AI Loop.
"""

from typing import Any

from mind_swarm.agent.memory.provider import ContextProvider
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class MessageManager:
    """Handles message storage and context management."""

    def __init__(self) -> None:
        """Initialize the message manager."""
        pass

    async def store_messages_atomically(
        self,
        context_provider: ContextProvider,
        user_message: str | None,
        assistant_response: str,
        tool_results: list[dict[str, Any]] | None = None,
        reasoning: str | None = None,
        tool_calls: list[dict[str, Any]] | None = None,
    ) -> None:
        """Store user message, assistant response, and tool results atomically.

        Args:
            context_provider: Context provider for message storage
            user_message: User's input message
            assistant_response: Assistant's response
            tool_results: Optional tool execution results
            reasoning: Optional reasoning content
            tool_calls: Optional tool calls made by the assistant
        """
        try:
            # Start atomic operation
            if hasattr(context_provider, "begin_atomic"):
                context_provider.begin_atomic()

            # Store user message if provided
            if user_message is not None:
                context_provider.store_message(
                    {"role": "user", "content": user_message}
                )

            # Store assistant response
            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": assistant_response,
            }

            # Add reasoning if present (for models that support it)
            if reasoning:
                assistant_msg["reasoning"] = reasoning

            # Add tool calls if present (CRITICAL for Gemini API compatibility)
            if tool_calls:
                assistant_msg["tool_calls"] = tool_calls

            context_provider.store_message(assistant_msg)

            # Store tool results if present
            if tool_results:
                for result in tool_results:
                    tool_msg = {
                        "role": "tool",
                        "tool_call_id": result.get("tool_call_id", "unknown"),
                        "content": self._format_tool_result(result),
                    }
                    context_provider.store_message(tool_msg)

            # Commit atomic operation
            if hasattr(context_provider, "commit_atomic"):
                context_provider.commit_atomic()

        except Exception as e:
            logger.error(f"Error storing messages atomically: {e}")
            # Rollback if possible
            if hasattr(context_provider, "rollback_atomic"):
                context_provider.rollback_atomic()
            raise

    def _format_tool_result(self, result: dict[str, Any]) -> str:
        """Format tool result for storage.

        Args:
            result: Tool execution result

        Returns:
            Formatted result string
        """
        if "error" in result:
            return f"Error: {result['error']}"
        elif "output" in result:
            output = result["output"]
            # Handle different output types
            if isinstance(output, str):
                return output
            elif isinstance(output, dict):
                import json

                return json.dumps(output, indent=2)
            else:
                return str(output)
        else:
            return "No output"

    async def validate_context_size(
        self,
        messages: list[dict[str, Any]],
        context_provider: ContextProvider | None = None,
    ) -> tuple[bool, str]:
        """Validate that the context size is within limits.

        Args:
            messages: List of messages to validate
            context_provider: Optional context provider for token counting

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Check message count
        if len(messages) > 1000:  # Reasonable limit
            return False, f"Too many messages: {len(messages)} > 1000"

        # Check for empty messages
        if not messages:
            return False, "No messages provided"

        # Validate message structure
        for i, msg in enumerate(messages):
            if not isinstance(msg, dict):
                return False, f"Message {i} is not a dictionary"  # type: ignore[unreachable]
            if "role" not in msg:
                return False, f"Message {i} missing 'role' field"
            if "content" not in msg:
                return False, f"Message {i} missing 'content' field"

        # Check token count if context provider supports it
        if context_provider and hasattr(context_provider, "get_token_count"):
            token_count = context_provider.get_token_count()
            max_tokens = getattr(context_provider, "max_tokens", 100000)

            if token_count > max_tokens:
                return (
                    False,
                    f"Context too large: {token_count} tokens > {max_tokens} max",
                )

        return True, ""

    def prepare_messages_for_api(
        self, messages: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Prepare messages for API consumption.

        Ensures messages are in the correct format and handles any
        necessary transformations.

        Args:
            messages: Raw messages from context

        Returns:
            Messages ready for API
        """
        prepared = []

        for msg in messages:
            # Create clean message
            clean_msg = {"role": msg["role"], "content": msg["content"]}

            # Add optional fields
            if "name" in msg:
                clean_msg["name"] = msg["name"]
            if "tool_calls" in msg:
                clean_msg["tool_calls"] = msg["tool_calls"]
            if "tool_call_id" in msg:
                clean_msg["tool_call_id"] = msg["tool_call_id"]

            prepared.append(clean_msg)

        return prepared
