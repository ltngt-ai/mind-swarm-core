"""Refactored AI Loop using component-based architecture.

This module orchestrates AI interactions by composing focused components:
- StreamProcessor: Handles response streaming and postprocessing
- ToolExecutor: Manages tool execution
- MessageManager: Handles message storage
- AgentStateManager: Extracts and logs agent states
- ContinuationHandler: Manages multi-turn conversations
"""

import asyncio
from collections.abc import Callable
from typing import Any

from mindswarm.context.provider import ContextProvider
from mindswarm.core.logging import get_logger, get_narrative_logger
from mindswarm.services.ai_execution.agent_state_manager import AgentStateManager
from mindswarm.services.ai_execution.ai_config import AgentContext, AIExecutionConfig
from mindswarm.services.ai_execution.continuation_handler import ContinuationHandler
from mindswarm.services.ai_execution.message_manager import MessageManager
from mindswarm.services.ai_execution.stream_processor import StreamProcessor
from mindswarm.services.ai_execution.tool_executor import ToolExecutor
from mindswarm.services.ai_providers.base import AIService
from mindswarm.tools.tool_registry import get_tool_registry

logger = get_logger(__name__)


class AILoop:
    """AI loop that processes messages using composed components."""

    def __init__(
        self,
        config: AIExecutionConfig,
        ai_service: AIService,
        agent_context: AgentContext,
    ):
        """Initialize the AI loop.

        Args:
            config: AI configuration settings
            ai_service: The AI service instance for chat completions
            agent_context: Context about the agent (project_id, agent_id, etc.) - REQUIRED
        """
        self.config = config
        self.ai_service = ai_service
        self.agent_context = agent_context

        # Initialize components
        self.stream_processor = StreamProcessor()
        self.tool_executor = ToolExecutor(agent_context)
        self.message_manager = MessageManager()
        self.state_manager = AgentStateManager(agent_context)
        self.continuation_handler = ContinuationHandler(
            config, ai_service, agent_context
        )

        # Store reference for tool logging
        self._last_context_provider: ContextProvider | None = None

    async def process_with_context(
        self,
        message: str,
        context_provider: ContextProvider,
        on_stream_chunk: Callable[[str], Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        timeout: float | None = None,
        store_messages: bool = True,
        response_format: dict[str, Any] | None = None,
        **generation_params: Any,
    ) -> dict[str, Any]:
        """Process a message using the provided context.

        Args:
            message: The user message to process
            context_provider: Context provider for message history
            on_stream_chunk: Optional callback for streaming chunks
            tools: Optional list of tool definitions to use
            timeout: Optional timeout in seconds
            store_messages: Whether to store messages in context (default: True)
            response_format: Optional structured output format (JSON Schema)
            **generation_params: Additional AI generation parameters

        Returns:
            Dict containing response, finish_reason, tool_calls, error
        """
        result: dict[str, Any] = {
            "response": None,
            "finish_reason": None,
            "tool_calls": None,
            "error": None,
        }

        try:
            # Pass model info to context if it supports it
            if hasattr(context_provider, "set_model_info"):
                context_provider.set_model_info(self.config.model_id)

            # Store context provider reference for tool logging
            self._last_context_provider = context_provider

            # Get message history
            messages = context_provider.retrieve_messages()
            logger.debug(f"Retrieved {len(messages)} messages from context")

            # Validate messages are dicts
            validated_messages = self._validate_messages(messages)

            # Add current message to messages for AI (but don't store yet)
            working_messages = validated_messages + [
                {"role": "user", "content": message}
            ]

            # Log the prompt to narrative logger
            narrative_logger = get_narrative_logger()
            # Agent context MUST have agent_id and project_id
            assert (
                "agent_id" in self.agent_context
            ), "agent_id is required in agent_context"
            assert (
                "project_id" in self.agent_context
            ), "project_id is required in agent_context"

            narrative_logger.log_agent_prompt(
                self.agent_context["agent_id"],
                message,
                str(self.agent_context.get("agent_name", "")) or None,
            )

            # Get tools if not provided
            if tools is None:
                tools = get_tool_registry().get_all_tool_definitions()

            # Validate context size
            await self._validate_context_size(working_messages, context_provider)

            # Get initial response
            response_data = await self._get_ai_response(
                working_messages=working_messages,
                tools=tools,
                response_format=response_format,
                on_stream_chunk=on_stream_chunk,
                timeout=timeout,
                generation_params=generation_params,
            )

            # Store original user message for continuation handler
            response_data["original_user_message"] = message

            # Execute initial tool calls if present
            if response_data.get("tool_calls"):
                tool_results = await self.tool_executor.execute_tool_calls(
                    response_data["tool_calls"],
                    timeout=120.0,  # Default tool timeout
                )
                response_data["tool_results"] = tool_results

            # Update result
            result.update(response_data)

            # Extract agent state from initial response
            self.state_manager.update_response_with_state(
                response_data, result, "AGENT STATE"
            )

            # LEGACY-STYLE CONTINUATION LOOP: If we got tool calls, continue until final response
            continuation_count = 0
            max_continuations = 100
            user_message_stored = False

            while (
                response_data.get("finish_reason") == "tool_calls"
                and continuation_count < max_continuations
            ):
                logger.info(
                    f"🔄 CONTINUING after tool calls (iteration {continuation_count + 1})"
                )

                # Store the messages first (user + assistant + tool results) - EXACTLY like LEGACY
                if store_messages:
                    await self._store_messages_atomically_legacy(
                        context_provider, message, response_data
                    )
                    # Mark that user message is already stored
                    user_message_stored = True

                # Continue processing with updated context (including tool results)
                if hasattr(context_provider, "set_model_info"):
                    context_provider.set_model_info(self.config.model_id)

                # Get updated messages (now includes tool results)
                messages = context_provider.retrieve_messages()

                # Get continuation response - this is the "empty poke" with tool results in context
                response_data = await self._get_ai_response(
                    working_messages=messages,
                    tools=tools,
                    response_format=response_format,
                    on_stream_chunk=on_stream_chunk,
                    timeout=timeout,
                    generation_params=generation_params,
                )

                # Execute any new tool calls
                if response_data.get("tool_calls"):
                    tool_results = await self.tool_executor.execute_tool_calls(
                        response_data["tool_calls"],
                        timeout=120.0,
                    )
                    response_data["tool_results"] = tool_results

                # Update result with latest response
                result.update(response_data)

                # Extract agent state from continuation response
                self.state_manager.update_response_with_state(
                    response_data, result, "CONTINUATION AGENT STATE"
                )

                continuation_count += 1

                # Safety check for infinite loops
                if continuation_count >= max_continuations:
                    error_msg = f"FATAL: Reached maximum continuations ({max_continuations}). Agent workflow exceeded limits!"
                    logger.error(error_msg)
                    result["error"] = error_msg
                    result["finish_reason"] = "error"
                    break

            # Store messages atomically if successful
            if store_messages and not user_message_stored:
                has_valid_response = not response_data.get("error") and (
                    response_data.get("response")
                    or response_data.get("reasoning")
                    or response_data.get("tool_calls")
                )

                if has_valid_response:
                    await self._store_final_messages(
                        context_provider, message, response_data
                    )
                else:
                    logger.warning("Not storing messages due to empty/error response")

        except asyncio.TimeoutError:
            error_msg = "AI service timeout: The AI did not respond in time."
            result["error"] = error_msg
            logger.error(error_msg)
        except Exception as e:
            error_msg = f"Error processing message: {str(e)}"
            result["error"] = e
            logger.exception(error_msg)

        return result

    async def process_messages(
        self,
        messages: list[dict[str, Any]],
        on_stream_chunk: Callable[[str], Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        timeout: float | None = None,
        response_format: dict[str, Any] | None = None,
        **generation_params: Any,
    ) -> dict[str, Any]:
        """Process messages directly without using a context provider.

        Args:
            messages: List of message dictionaries
            on_stream_chunk: Optional callback for streaming chunks
            tools: Optional list of tool definitions
            timeout: Optional timeout in seconds
            response_format: Optional structured output format
            **generation_params: Additional AI generation parameters

        Returns:
            Dict containing response data
        """
        result: dict[str, Any] = {
            "response": None,
            "finish_reason": None,
            "tool_calls": None,
            "error": None,
        }

        try:
            # Get tools if not provided
            if tools is None:
                tools = get_tool_registry().get_all_tool_definitions()

            # Validate context size
            await self._validate_context_size(messages, None)

            # Get AI response
            response_data = await self._get_ai_response(
                working_messages=messages,
                tools=tools,
                response_format=response_format,
                on_stream_chunk=on_stream_chunk,
                timeout=timeout,
                generation_params=generation_params,
            )

            # Execute tool calls if present
            if response_data.get("tool_calls"):
                tool_results = await self.tool_executor.execute_tool_calls(
                    response_data["tool_calls"],
                    timeout=120.0,
                )
                response_data["tool_results"] = tool_results

            result.update(response_data)

        except asyncio.TimeoutError:
            error_msg = "AI service timeout"
            result["error"] = error_msg
            logger.error(error_msg)
        except Exception as e:
            error_msg = f"Error processing messages: {str(e)}"
            result["error"] = e
            logger.exception(error_msg)

        return result

    async def _store_messages_atomically_legacy(
        self,
        context_provider: ContextProvider,
        user_message: str | None,
        response_data: dict[str, Any],
    ) -> None:
        """Store user message, assistant response, and tool results atomically - LEGACY style.

        Args:
            context_provider: Context provider for storing messages
            user_message: The user message to store (can be None if already stored)
            response_data: The AI response data containing tool calls and results
        """
        import json

        # Store user message if provided
        if user_message:
            user_msg = {"role": "user", "content": user_message}
            context_provider.store_message(user_msg)
            logger.info("✅ ATOMIC: Stored user message")

        # Store assistant message
        assistant_message: dict[str, Any] = {"role": "assistant"}

        # Handle content and reasoning
        if response_data.get("response"):
            assistant_message["content"] = response_data["response"]
        elif response_data.get("reasoning"):
            assistant_message["content"] = response_data["reasoning"]
        elif response_data.get("tool_calls"):
            # If only tool calls, no content needed - empty content is fine
            assistant_message["content"] = ""

        # Store reasoning separately if available
        if response_data.get("reasoning"):
            assistant_message["reasoning"] = response_data["reasoning"]

        # CRITICAL: Add tool calls to assistant message
        if response_data.get("tool_calls"):
            assistant_message["tool_calls"] = response_data["tool_calls"]

        context_provider.store_message(assistant_message)
        logger.info(
            f"✅ ATOMIC: Stored assistant message with {len(response_data.get('tool_calls', []))} tool calls"
        )

        # Store tool results if present
        if response_data.get("tool_calls") and response_data.get("tool_results"):
            tool_results = response_data["tool_results"]
            for i, tool_call in enumerate(response_data["tool_calls"]):
                if i < len(tool_results):
                    tool_result = tool_results[i]
                    tool_name = tool_call.get("function", {}).get("name", "unknown")

                    # Convert tool result to JSON string for the content field
                    try:
                        content = json.dumps(tool_result)
                    except (TypeError, ValueError):
                        content = str(tool_result)

                    # Store tool result message in OpenRouter format
                    tool_message = {
                        "role": "tool",
                        "tool_call_id": tool_call.get("id"),
                        "name": tool_name,
                        "content": content,
                    }
                    context_provider.store_message(tool_message)
                    logger.info(
                        f"🔄 STORED TOOL RESULT for {tool_name} (ID: {tool_call.get('id')})"
                    )

    def _validate_messages(self, messages: list[Any]) -> list[dict[str, Any]]:
        """Ensure all messages are dicts.

        Args:
            messages: Raw messages from context

        Returns:
            Validated list of message dicts
        """
        validated_messages: list[dict[str, Any]] = []

        for msg in messages:
            if isinstance(msg, str):
                logger.warning(f"Converting string message to dict: {msg[:100]}...")
                validated_messages.append({"role": "user", "content": msg})
            elif isinstance(msg, dict):
                validated_messages.append(msg)
            else:
                logger.error(f"Skipping unexpected message type: {type(msg)}")

        return validated_messages

    async def _get_ai_response(
        self,
        working_messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        response_format: dict[str, Any] | None,
        on_stream_chunk: Callable[[str], Any] | None,
        timeout: float | None,
        generation_params: dict[str, Any],
    ) -> dict[str, Any]:
        """Get AI response with retry logic for empty responses.

        Args:
            working_messages: Messages to send to AI
            tools: Tool definitions
            response_format: Optional structured output format
            on_stream_chunk: Optional streaming callback
            timeout: Optional timeout
            generation_params: Additional generation parameters

        Returns:
            Response data dictionary
        """
        max_retries = 3
        retry_count = 0

        while retry_count < max_retries:
            # Create log prefix - we know these exist from assertions above
            log_prefix = (
                f"[{self.agent_context['project_id']}/{self.agent_context['agent_id']}]"
            )

            # Merge config with generation params
            params = {**self.config.__dict__, **generation_params}

            # Create stream
            stream = self.ai_service.stream_chat_completion(
                messages=working_messages,
                tools=tools,
                response_format=response_format,
                **params,
            )

            # Process stream
            if timeout:
                response_data = await asyncio.wait_for(
                    self.stream_processor.process_stream(
                        stream, on_stream_chunk, response_format, log_prefix
                    ),
                    timeout=timeout,
                )
            else:
                response_data = await self.stream_processor.process_stream(
                    stream, on_stream_chunk, response_format, log_prefix
                )

            # Log the AI response to narrative logger
            narrative_logger = get_narrative_logger()
            if response_data.get("response"):
                narrative_logger.log_agent_monologue(
                    self.agent_context["agent_id"],
                    response_data["response"],
                    str(self.agent_context.get("agent_name", "")) or None,
                )

            # Log token usage if available
            if response_data.get("usage"):
                narrative_logger.log_token_usage(
                    self.agent_context["agent_id"],
                    response_data["usage"],
                    "AI Response",
                    str(self.agent_context.get("agent_name", "")) or None,
                )

            # Check for empty response
            if (
                not response_data.get("error")
                and not response_data.get("response")
                and not response_data.get("reasoning")
                and not response_data.get("tool_calls")
                and response_data.get("finish_reason") == "stop"
            ):
                retry_count += 1
                if retry_count < max_retries:
                    logger.warning(
                        f"Empty response, retrying ({retry_count}/{max_retries})..."
                    )
                    await asyncio.sleep(1.0 * retry_count)
                    continue
                else:
                    logger.error(f"Empty response persists after {max_retries} retries")

            # Handle reasoning-only response
            if (
                not response_data.get("error")
                and not response_data.get("response")
                and response_data.get("reasoning")
            ):
                logger.info("Got reasoning-only response")
                response_data["response"] = response_data["reasoning"]

            # Got valid response or error
            break

        return response_data

    async def _store_final_messages(
        self,
        context_provider: ContextProvider,
        user_message: str,
        response_data: dict[str, Any],
    ) -> None:
        """Store final messages after successful processing.

        Args:
            context_provider: Context provider
            user_message: User's message
            response_data: AI response data
        """
        logger.info("Storing user message and assistant response")

        # Store user message
        context_provider.store_message({"role": "user", "content": user_message})

        # Prepare assistant message
        assistant_message: dict[str, Any] = {"role": "assistant"}

        if response_data.get("response"):
            # Clean response if needed
            content = response_data["response"]
            if isinstance(content, str) and content.strip().startswith("{"):
                # Check for partial JSON without user-facing content
                if (
                    '"analysis"' in content
                    and '"commentary"' in content
                    and '"final"' not in content
                ):
                    logger.warning("Suppressing partial JSON from context")
                    assistant_message["content"] = "[Processing...]"
                else:
                    assistant_message["content"] = content
            else:
                assistant_message["content"] = content
        elif response_data.get("reasoning"):
            assistant_message["content"] = response_data["reasoning"]

        # Add reasoning if available
        if response_data.get("reasoning"):
            assistant_message["reasoning"] = response_data["reasoning"]

        # Add tool calls if present
        if response_data.get("tool_calls"):
            assistant_message["tool_calls"] = response_data["tool_calls"]

        context_provider.store_message(assistant_message)

        # Store tool results if present
        if response_data.get("tool_calls") and response_data.get("tool_results"):
            await self._store_tool_results(
                context_provider,
                response_data["tool_calls"],
                response_data["tool_results"],
            )

    async def _store_tool_results(
        self,
        context_provider: ContextProvider,
        tool_calls: list[dict[str, Any]],
        tool_results: list[Any],
    ) -> None:
        """Store tool results as separate messages.

        Args:
            context_provider: Context provider
            tool_calls: List of tool calls
            tool_results: List of tool results
        """
        import json

        for i, tool_call in enumerate(tool_calls):
            if i < len(tool_results):
                tool_result = tool_results[i]
                tool_name = tool_call.get("function", {}).get("name", "unknown")

                # Convert result to JSON string
                try:
                    content = json.dumps(tool_result)
                except (TypeError, ValueError):
                    content = str(tool_result)

                # Store tool result message
                tool_message = {
                    "role": "tool",
                    "tool_call_id": tool_call.get("id"),
                    "name": tool_name,
                    "content": content,
                }
                context_provider.store_message(tool_message)
                logger.info(f"Stored tool result for {tool_name}")

    async def _validate_context_size(
        self, messages: list[dict[str, Any]], context_provider: ContextProvider | None
    ) -> None:
        """Validate context size before making API request.

        Args:
            messages: Messages to validate
            context_provider: Optional context provider
        """
        # Basic validation
        is_valid, error_msg = await self.message_manager.validate_context_size(
            messages, context_provider
        )

        if not is_valid:
            raise ValueError(f"Context validation failed: {error_msg}")

        # Additional context size checks if provider supports it
        if context_provider and hasattr(context_provider, "_context"):
            try:
                from mindswarm.context.context_size_manager import (
                    get_context_size_manager,
                )
                from mindswarm.context.unified_context import UnifiedContext

                if isinstance(context_provider._context, UnifiedContext):
                    context = context_provider._context
                    size_manager = get_context_size_manager()

                    # Check context size
                    is_ok, warning_message = size_manager.check_context_before_request(
                        context, self.config.model_id, self.config.provider
                    )

                    if warning_message:
                        if is_ok:
                            logger.warning(f"Context warning: {warning_message}")
                        else:
                            raise ValueError(f"Context too large: {warning_message}")

            except ImportError:
                # Context size manager not available
                pass
