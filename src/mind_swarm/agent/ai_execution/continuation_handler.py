"""Continuation Handler for AI Loop.

This module manages multi-turn conversations after tool calls, handling the
continuation loop logic for when the AI needs to continue processing after
executing tools.
"""

import asyncio
from collections.abc import AsyncGenerator, Callable
from typing import Any

from mind_swarm.agent.ai_execution.agent_state_manager import AgentStateManager
from mind_swarm.agent.ai_execution.ai_config import AgentContext, AIExecutionConfig
from mind_swarm.agent.ai_execution.message_manager import MessageManager
from mind_swarm.agent.ai_execution.stream_processor import StreamProcessor
from mind_swarm.agent.ai_execution.tool_executor import ToolExecutor
from mind_swarm.agent.memory.provider import ContextProvider
from mind_swarm.core.logging import get_logger
from mind_swarm.services.ai_providers.base import AIService, AIStreamChunk

logger = get_logger(__name__)

# Maximum number of continuation loops after tool calls to prevent infinite loops
# This is high enough for complex workflows but prevents runaway agents
MAX_CONTINUATIONS = 100


class ContinuationHandler:
    """Handles continuation logic for multi-turn conversations after tool calls."""

    def __init__(
        self,
        config: AIExecutionConfig,
        ai_service: AIService,
        agent_context: AgentContext,
    ):
        """Initialize the continuation handler.

        Args:
            config: AI execution configuration
            ai_service: The AI service instance
            agent_context: Required agent context
        """
        self.config = config
        self.ai_service = ai_service
        self.agent_context = agent_context

        # Initialize helper components
        self.stream_processor = StreamProcessor()
        self.tool_executor = ToolExecutor(agent_context)
        self.message_manager = MessageManager()
        self.state_manager = AgentStateManager(agent_context)

    async def handle_continuations(
        self,
        initial_response_data: dict[str, Any],
        result: dict[str, Any],
        context_provider: ContextProvider,
        tools: list[dict[str, Any]] | None,
        response_format: dict[str, Any] | None,
        on_stream_chunk: Callable[[str], Any] | None,
        timeout: float | None,
        store_messages: bool,
        generation_params: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Handle continuation loop after initial tool calls.

        Args:
            initial_response_data: The initial AI response containing tool calls
            result: The result dictionary to update
            context_provider: Context provider for message storage
            tools: Tool definitions
            response_format: Optional structured output format
            on_stream_chunk: Optional streaming callback
            timeout: Optional timeout in seconds
            store_messages: Whether to store messages
            generation_params: Additional generation parameters

        Returns:
            Tuple of (final_response_data, updated_result)
        """
        response_data = initial_response_data
        continuation_count = 0

        # CONTINUATION LOOP: If we got tool calls, continue until we get a final response
        while (
            response_data.get("finish_reason") == "tool_calls"
            and continuation_count < MAX_CONTINUATIONS
        ):
            logger.info(
                f"🔄 CONTINUING after tool calls (iteration {continuation_count + 1})"
            )

            # Store the messages first (user + assistant + tool results)
            if store_messages:
                # Only store user message on first continuation
                user_message = (
                    None
                    if continuation_count > 0
                    else initial_response_data.get("original_user_message")
                )
                await self.message_manager.store_messages_atomically(
                    context_provider,
                    user_message,
                    response_data.get("response", ""),
                    response_data.get("tool_results"),
                    response_data.get("reasoning"),
                    response_data.get("tool_calls"),
                )

            # Continue processing with updated context
            # Re-set model info in case context was recreated
            if hasattr(context_provider, "set_model_info"):
                context_provider.set_model_info(self.config.model_id)

            # Get updated messages
            messages = context_provider.retrieve_messages()

            # Get continuation response
            response_data = await self._get_continuation_response(
                messages=messages,
                tools=tools,
                response_format=response_format,
                on_stream_chunk=on_stream_chunk,
                context_provider=context_provider,
                timeout=timeout,
                **generation_params,
            )

            # Execute tool calls if present
            if response_data.get("tool_calls"):
                tool_results = await self.tool_executor.execute_tool_calls(
                    response_data["tool_calls"],
                    timeout=120.0,  # Default tool timeout
                )
                response_data["tool_results"] = tool_results
                
                # Check for state override from tools (e.g., check_mail blocking)
                for tool_result in tool_results:
                    if isinstance(tool_result, dict) and "output" in tool_result:
                        output = tool_result["output"]
                        if isinstance(output, dict) and "override_agent_state" in output:
                            override_state = output["override_agent_state"]
                            logger.info(f"Tool requested state override to: {override_state}")
                            # Store the override in result and response_data
                            result["agent_state"] = override_state
                            response_data["agent_state"] = override_state

            # Update result with latest response
            result.update(response_data)

            # Extract agent state from the continuation response
            self.state_manager.update_response_with_state(
                response_data, result, "CONTINUATION AGENT STATE"
            )

            continuation_count += 1

            # If we hit max continuations, this is a fatal error
            if continuation_count >= MAX_CONTINUATIONS:
                error_msg = f"FATAL: Reached maximum continuations ({MAX_CONTINUATIONS}). Agent workflow exceeded limits!"
                logger.error(error_msg)
                result["error"] = error_msg
                result["finish_reason"] = "error"

                # Log to narrative logger
                agent_id = self.agent_context.get("agent_id", "unknown")
                narrative_logger = self.agent_context.get("narrative_logger")
                if narrative_logger:
                    narrative_logger.log_error(
                        agent_id,
                        f"FATAL: Exceeded maximum continuations ({MAX_CONTINUATIONS})",
                        None,  # agent_name not in AgentContext
                    )
                break

        return response_data, result

    async def _get_continuation_response(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        response_format: dict[str, Any] | None,
        on_stream_chunk: Callable[[str], Any] | None,
        context_provider: ContextProvider,
        timeout: float | None,
        **generation_params: Any,
    ) -> dict[str, Any]:
        """Get a continuation response after tool calls.

        Args:
            messages: Current message history
            tools: Tool definitions
            response_format: Optional structured output format
            on_stream_chunk: Optional streaming callback
            context_provider: Context provider for the conversation
            timeout: Optional timeout in seconds
            **generation_params: Additional generation parameters

        Returns:
            Response data dictionary
        """
        # Create log prefix
        log_prefix = f"[{self.agent_context.get('project_id', 'unknown')}/{self.agent_context.get('agent_id', 'unknown')}]"

        # Merge config with generation params
        params = {**self.config.__dict__, **generation_params}

        # Create stream
        stream: AsyncGenerator[AIStreamChunk, None] = self.ai_service.stream_chat_completion(  # type: ignore[assignment]
            messages=messages,
            tools=tools,
            response_format=response_format,
            **params,
        )

        # Process stream with timeout if specified
        if timeout:
            return await asyncio.wait_for(
                self.stream_processor.process_stream(
                    stream, on_stream_chunk, response_format, log_prefix
                ),
                timeout=timeout,
            )
        else:
            return await self.stream_processor.process_stream(
                stream, on_stream_chunk, response_format, log_prefix
            )
