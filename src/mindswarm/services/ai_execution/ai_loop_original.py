"""
Module: mindswarm/ai_loop/stateless_ai_loop.py
Purpose: Implementation of StatelessAILoop class

Stateless AILoop implementation that works without delegates.
This provides a cleaner interface for direct usage without the complexity
of delegate management and event notifications.

Key Components:
- StatelessAILoop:

Usage:
    statelessailoop = StatelessAILoop()
    result = statelessailoop.process_with_context()

Dependencies:
- logging
- asyncio
- types

Related:
- See docs/archive/debugging-session-2025-05-30-consolidated.md
- See docs/archive/refactor_tracking/REFACTOR_CODE_MAP_SUMMARY.md
- See docs/archive/consolidated_phase2/PR_DESCRIPTION.md

"""

import asyncio
import json
import re
from collections.abc import AsyncIterator, Callable
from typing import Any

from mindswarm.context.provider import ContextProvider
from mindswarm.core.logging import get_logger, get_narrative_logger
from mindswarm.services.ai_execution.ai_config import AgentContext, AIExecutionConfig
from mindswarm.services.ai_execution.tool_call_accumulator import ToolCallAccumulator
from mindswarm.services.ai_providers.base import AIService
from mindswarm.tools.tool_registry import get_tool_registry

logger = get_logger(__name__)

# Maximum number of continuation loops after tool calls to prevent infinite loops
# This is high enough for complex workflows but prevents runaway agents
MAX_CONTINUATIONS = 100


class AILoop:
    """
    AI loop that processes messages directly without maintaining session state.
    """

    def __init__(
        self,
        config: AIExecutionConfig,
        ai_service: AIService,
        agent_context: AgentContext,
    ):
        """
        Initialize the AI loop.

        Args:
            config: AI configuration settings
            ai_service: The AI service instance for chat completions
            agent_context: Context about the agent (project_id, agent_id, etc.) - REQUIRED
        """
        self.config = config
        self.ai_service = ai_service
        self.agent_context = agent_context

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
        """
        Process a message using the provided context.

        Args:
            message: The user message to process
            context_provider: Context provider for message history
            on_stream_chunk: Optional callback for streaming chunks
            tools: Optional list of tool definitions to use
            timeout: Optional timeout in seconds
            store_messages: Whether to store messages in context (default: True)
            response_format: Optional structured output format (JSON Schema)
            **generation_params: Additional AI generation parameters (temperature, max_tokens, etc.)

        Returns:
            Dict containing:
                - response: The AI response text
                - finish_reason: The reason the AI stopped
                - tool_calls: Any tool calls made by the AI
                - error: Any error that occurred
        """
        result: dict[str, Any] = {
            "response": None,
            "finish_reason": None,
            "tool_calls": None,
            "error": None,
        }

        try:
            # ATOMIC MESSAGE HANDLING: Don't store user message yet
            # We'll only store it if we get a successful response

            # Pass model info to context if it supports it
            if hasattr(context_provider, "set_model_info") and hasattr(
                self.config, "model_id"
            ):
                context_provider.set_model_info(self.config.model_id)

            # Store context provider reference for tool logging
            self._last_context_provider = context_provider

            # Get message history
            messages = context_provider.retrieve_messages()
            logger.debug(f"🔍 RETRIEVED MESSAGES COUNT: {len(messages)}")
            for i, msg in enumerate(messages):
                if isinstance(msg, dict):
                    content = msg.get("content", "")
                    if isinstance(content, str):
                        content_preview = (
                            content[:50] + "..." if len(content) > 50 else content
                        )
                    else:
                        content_preview = str(content)[:50] + "..."
                    logger.debug(
                        f"🔍 MESSAGE {i}: role={msg.get('role', 'unknown')} content={content_preview}"
                    )
                else:
                    logger.debug(f"🔍 MESSAGE {i}: {type(msg)} {str(msg)[:50]}...")  # type: ignore[unreachable]

            # Ensure all messages are dicts (defensive programming)
            validated_messages: list[dict[str, Any]] = []
            for msg in messages:
                if isinstance(msg, str):  # type: ignore[unreachable]
                    logger.warning(  # type: ignore[unreachable]
                        f"Found string message in context, converting to dict: {msg[:100]}..."
                    )
                    validated_messages.append({"role": "user", "content": msg})
                elif isinstance(msg, dict):
                    validated_messages.append(msg)
                else:
                    logger.error(  # type: ignore[unreachable]
                        f"Found unexpected message type in context: {type(msg)}"
                    )
                    # Skip invalid messages
                    continue
            messages = validated_messages

            if messages and isinstance(messages[0], dict):
                first_role = messages[0].get("role", "unknown")
            else:
                first_role = "N/A"
            logger.debug(
                f"Processing with {len(messages)} messages, first message role: {first_role}"
            )

            # Always add the current message to the messages we send to AI
            # (but don't store it in context yet - that's atomic)
            working_messages = messages + [{"role": "user", "content": message}]

            # Get tools if not provided
            if tools is None:
                tools = get_tool_registry().get_all_tool_definitions()

            # Create the streaming coroutine
            async def run_stream() -> dict[str, Any]:
                # LOG EXACTLY WHAT MESSAGES WE'RE SENDING TO THE AI
                logger.debug(f"🚨 SENDING TO AI: {len(working_messages)} messages")
                for i, msg in enumerate(working_messages):
                    role = msg.get("role", "unknown")
                    content = msg.get("content", "")
                    preview = content[:100] + "..." if len(content) > 100 else content
                    logger.debug(f"🚨 MSG[{i}] role={role} content={preview}")

                # Check context size before making request
                await self._validate_context_size(working_messages, context_provider)

                # Merge config with generation params (generation params take precedence)
                params = {**self.config.__dict__, **generation_params}
                stream = await self.ai_service.stream_chat_completion(
                    messages=working_messages,
                    tools=tools,
                    response_format=response_format,
                    **params,
                )
                return await self._process_stream(
                    stream, on_stream_chunk, response_format, context_provider
                )

            # Run with timeout if specified, with retry logic for empty responses
            max_retries = 3
            retry_count = 0

            while retry_count < max_retries:
                if timeout:
                    response_data = await asyncio.wait_for(
                        run_stream(), timeout=timeout
                    )
                else:
                    response_data = await run_stream()

                # Check if we got an empty response (no error but no content or reasoning)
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
                            f"Empty response received (no content or reasoning), retrying ({retry_count}/{max_retries})..."
                        )
                        await asyncio.sleep(1.0 * retry_count)  # Exponential backoff
                        continue
                    else:
                        logger.error(
                            f"Empty response persists after {max_retries} retries"
                        )

                # If we have reasoning but no content, that's valid - don't retry
                if (
                    not response_data.get("error")
                    and not response_data.get("response")
                    and response_data.get("reasoning")
                ):
                    logger.info(
                        f"Got reasoning-only response: {len(response_data.get('reasoning', ''))} chars"
                    )
                    # Combine reasoning with response for backward compatibility
                    if response_data.get("reasoning"):
                        response_data["response"] = response_data["reasoning"]

                # Got a valid response or an error, break out of retry loop
                break

            # Update result
            result.update(response_data)

            # Extract agent state from response if present (before continuation loop)
            self._extract_and_update_agent_state(response_data, result, "AGENT STATE")

            # CONTINUATION LOOP: If we got tool calls, continue until we get a final response
            max_continuations = MAX_CONTINUATIONS
            continuation_count = 0

            while (
                response_data.get("finish_reason") == "tool_calls"
                and continuation_count < max_continuations
            ):
                logger.info(
                    f"🔄 CONTINUING after tool calls (iteration {continuation_count + 1})"
                )

                # Store the messages first (user + assistant + tool results)
                if store_messages:
                    await self._store_messages_atomically(
                        context_provider,
                        message if continuation_count == 0 else None,
                        response_data,
                    )

                # Continue processing with updated context
                # Re-set model info in case context was recreated
                if hasattr(context_provider, "set_model_info") and hasattr(
                    self.config, "model_id"
                ):
                    context_provider.set_model_info(self.config.model_id)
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

                # Update result with latest response
                result.update(response_data)

                # Extract agent state from the continuation response
                self._extract_and_update_agent_state(
                    response_data, result, "CONTINUATION AGENT STATE"
                )

                continuation_count += 1

                # If we hit max continuations, this is a fatal error
                if continuation_count >= max_continuations:
                    error_msg = f"FATAL: Reached maximum continuations ({max_continuations}). Agent workflow exceeded limits!"
                    logger.error(error_msg)
                    result["error"] = error_msg
                    result["finish_reason"] = "error"

                    # Log to narrative logger
                    if self.agent_context and self.agent_context.get("agent_id"):
                        narrative_logger = get_narrative_logger()
                        narrative_logger.log_error(
                            self.agent_context["agent_id"],
                            f"FATAL: Exceeded maximum continuations ({max_continuations})",
                            self.agent_context.get("agent_name"),
                        )
                    break

            # ATOMIC MESSAGE HANDLING: Only store messages if we got a successful response
            if (
                store_messages and message is not None
            ):  # message is None if already stored above
                # Check if we have a valid response (not empty and no error)
                has_valid_response = not response_data.get("error") and (
                    response_data.get("response")
                    or response_data.get("reasoning")
                    or response_data.get("tool_calls")
                )

                if has_valid_response:
                    # SUCCESS: Store both user and assistant messages atomically
                    logger.info("✅ ATOMIC: Storing user message and assistant response")

                    # Store user message
                    user_message = {"role": "user", "content": message}
                    context_provider.store_message(user_message)

                    # Store assistant message
                    assistant_message = {"role": "assistant"}

                    # Handle content and reasoning
                    if response_data.get("response"):
                        # Clean the response before storing to prevent JSON leakage
                        content = response_data["response"]
                        if isinstance(content, str) and content.strip().startswith("{"):
                            # This might be structured JSON - check if it has analysis/commentary without final
                            if (
                                '"analysis"' in content
                                and '"commentary"' in content
                                and '"final"' not in content
                            ):
                                # This is partial JSON without user-facing content - don't store it
                                logger.warning(
                                    "Suppressing partial JSON from being stored in context"
                                )
                                assistant_message["content"] = "[Processing...]"
                            else:
                                # Store as-is
                                assistant_message["content"] = content
                        else:
                            assistant_message["content"] = content
                    elif response_data.get("reasoning"):
                        # If we only have reasoning, use it as content for now
                        assistant_message["content"] = response_data["reasoning"]
                    elif response_data.get("tool_calls"):
                        # If only tool calls, no content needed
                        pass

                    # Store reasoning separately if available (for models that support it)
                    if response_data.get("reasoning"):
                        assistant_message["reasoning"] = response_data["reasoning"]

                    if response_data.get("tool_calls"):
                        assistant_message["tool_calls"] = response_data["tool_calls"]

                    context_provider.store_message(assistant_message)
                else:
                    # FAILURE: Don't store anything - maintain atomic consistency
                    logger.warning(
                        "❌ ATOMIC: Not storing messages due to empty/error response"
                    )
                    if response_data.get("error"):
                        logger.error(f"   Error: {response_data['error']}")
                    else:
                        logger.error(f"   Empty response after {max_retries} retries")

                # If there were tool calls, we need to store the tool results too
                if response_data.get("tool_calls") and response_data.get(
                    "tool_results"
                ):
                    # Store each tool result as a separate message
                    tool_results = response_data["tool_results"]
                    for i, tool_call in enumerate(response_data["tool_calls"]):
                        if i < len(tool_results):
                            tool_result = tool_results[i]
                            tool_name = tool_call.get("function", {}).get(
                                "name", "unknown"
                            )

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
                                "content": content,  # JSON string of the tool result
                            }
                            context_provider.store_message(tool_message)
                            logger.info(
                                f"🔄 STORED TOOL RESULT for {tool_name} (ID: {tool_call.get('id')})"
                            )

        except asyncio.TimeoutError:
            error_msg = "AI service timeout: The AI did not respond in time."
            result["error"] = error_msg
            logger.error(error_msg)

            # ATOMIC: Don't store anything on timeout
            if store_messages:
                logger.warning("❌ ATOMIC: Not storing messages due to timeout")

        except Exception as e:
            error_msg = f"Error processing message: {str(e)}"
            result["error"] = e
            logger.exception(error_msg)
            # Add more detail for debugging
            import traceback

            logger.error(f"Full traceback:\n{traceback.format_exc()}")

            # ATOMIC: Don't store anything on error
            if store_messages:
                logger.warning(
                    f"❌ ATOMIC: Not storing messages due to exception: {type(e).__name__}"
                )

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
        """
        Process messages directly without using a context provider.

        Args:
            messages: List of message dictionaries
            on_stream_chunk: Optional callback for streaming chunks
            tools: Optional list of tool definitions
            timeout: Optional timeout in seconds
            response_format: Optional structured output format (JSON Schema)
            **generation_params: Additional AI generation parameters (temperature, max_tokens, etc.)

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

            # Create the streaming coroutine
            async def run_stream() -> dict[str, Any]:
                # LOG EXACTLY WHAT MESSAGES WE'RE SENDING TO THE AI
                logger.debug(f"🚨 SENDING TO AI: {len(messages)} messages")
                for i, msg in enumerate(messages):
                    role = msg.get("role", "unknown")
                    content = msg.get("content", "")
                    preview = content[:100] + "..." if len(content) > 100 else content
                    logger.debug(f"🚨 MSG[{i}] role={role} content={preview}")

                # Check context size before making request
                await self._validate_context_size(messages, None)

                # Merge config with generation params (generation params take precedence)
                params = {**self.config.__dict__, **generation_params}
                stream = await self.ai_service.stream_chat_completion(
                    messages=messages,
                    tools=tools,
                    response_format=response_format,
                    **params,
                )
                return await self._process_stream(
                    stream, on_stream_chunk, response_format, None
                )

            # Run with timeout if specified
            if timeout:
                response_data = await asyncio.wait_for(run_stream(), timeout=timeout)
            else:
                response_data = await run_stream()

            result.update(response_data)

        except asyncio.TimeoutError:
            error_msg = "AI service timeout: The AI did not respond in time."
            result["error"] = error_msg
            logger.error(error_msg)

        except Exception as e:
            error_msg = f"Error processing messages: {str(e)}"
            result["error"] = e
            logger.exception(error_msg)

        return result

    def _determine_tool_strategy(self, tool_calls: list[dict[str, Any]]) -> str:
        """Determine tool execution strategy based on model capabilities and tool count"""
        try:
            model_id = getattr(self.config, "model_id", "unknown")
            num_tools = len(tool_calls)

            # Use the model capabilities configuration
            from mindswarm.core.ai_models import get_ai_model_capabilities

            capabilities = get_ai_model_capabilities(model_id)

            supports_multi_tool = capabilities.get("multi_tool", False)
            supports_parallel = capabilities.get("parallel_tools", False)
            max_tools = capabilities.get("max_tools_per_turn", 1)

            if num_tools == 0:
                return f"NO_TOOLS ({model_id})"
            elif num_tools == 1:
                if supports_multi_tool:
                    return f"MULTI_TOOL_MODEL_SINGLE_CALL ({model_id})"
                else:
                    return f"SINGLE_TOOL_MODEL_SINGLE_CALL ({model_id})"
            else:  # num_tools > 1
                if supports_multi_tool and supports_parallel:
                    return f"MULTI_TOOL_MODEL_PARALLEL ({model_id}) - {num_tools} tools"
                elif supports_multi_tool and not supports_parallel:
                    return (
                        f"MULTI_TOOL_MODEL_SEQUENTIAL ({model_id}) - {num_tools} tools"
                    )
                else:
                    return f"SINGLE_TOOL_MODEL_ERROR ({model_id}) - {num_tools} tools requested but max is {max_tools}"

        except Exception as e:
            return f"STRATEGY_ERROR: {str(e)}"

    async def _process_stream(
        self,
        stream: AsyncIterator[Any],
        on_stream_chunk: Callable[[str], Any] | None = None,
        response_format: dict[str, Any] | None = None,
        context_provider: ContextProvider | None = None,
    ) -> dict[str, Any]:
        """
        Process the AI response stream.

        Args:
            stream: The AI response stream
            on_stream_chunk: Optional callback for each chunk
            response_format: Optional response format used for structured output
            context_provider: Context provider for agent context (for tool execution)

        Returns:
            Dict with response data
        """
        full_response = ""
        full_reasoning = ""  # Accumulate reasoning tokens separately
        tool_accumulator = ToolCallAccumulator()
        finish_reason = None
        last_chunk = None

        # Initialize reasoning trace if configured
        reasoning_trace = None
        if (
            hasattr(self.config, "store_reasoning")
            and self.config.store_reasoning
            and hasattr(self, "agent_context")
            and self.agent_context
        ):
            try:
                # TODO: Import reasoning module when available
                # from ...reasoning import get_reasoning_trace_manager
                # trace_manager = get_reasoning_trace_manager()

                # Skip reasoning trace if module not available
                reasoning_trace = None
                reasoning_tokens = 0
            except Exception as e:
                logger.debug(f"Could not create reasoning trace: {e}")
                reasoning_trace = None

        try:
            # Handle coroutine types (from mocks)
            if hasattr(stream, "__await__"):
                stream = await stream  # type: ignore[misc]

            async for chunk in stream:
                last_chunk = chunk

                # Process content
                if chunk.delta_content:
                    full_response += chunk.delta_content
                    if on_stream_chunk:
                        await on_stream_chunk(chunk.delta_content)

                # Process reasoning tokens
                if hasattr(chunk, "delta_reasoning") and chunk.delta_reasoning:
                    full_reasoning += chunk.delta_reasoning

                    # Add to reasoning trace if available
                    # if reasoning_trace:
                    #     reasoning_trace.add_step(
                    #         content=chunk.delta_reasoning,
                    #         step_type="reasoning_token",
                    #         metadata={"chunk_index": len(full_reasoning)},
                    #     )

                    # For now, also stream reasoning as content to maintain compatibility
                    if on_stream_chunk:
                        await on_stream_chunk(chunk.delta_reasoning)

                # Accumulate tool calls
                if chunk.delta_tool_call_part:
                    if isinstance(chunk.delta_tool_call_part, list):
                        # Add tool call chunks to accumulator
                        tool_accumulator.add_chunk(chunk.delta_tool_call_part)
                    else:
                        # Log unexpected format
                        logger.warning(
                            f"Unexpected tool call format: {type(chunk.delta_tool_call_part)}"
                        )

                # Track finish reason
                if chunk.finish_reason:
                    finish_reason = chunk.finish_reason

            logger.info(
                f"🔄 STREAM FINISHED: finish_reason={finish_reason}, response_length={len(full_response)}, reasoning_length={len(full_reasoning)}"
            )

            # DEBUG: Log if we got an empty response but have reasoning
            if len(full_response) == 0 and len(full_reasoning) == 0:
                logger.debug(
                    f"🚨 EMPTY RESPONSE AND REASONING! finish_reason={finish_reason}, last_chunk={last_chunk}"
                )
            elif len(full_response) == 0 and len(full_reasoning) > 0:
                logger.warning(
                    f"⚠️ Empty response but got {len(full_reasoning)} chars of reasoning"
                )

            # Send final chunk notification
            if on_stream_chunk:
                final_content = (
                    last_chunk.delta_content
                    if last_chunk and last_chunk.delta_content
                    else ""
                )
                logger.info(f"🔄 SENDING FINAL CHUNK: length={len(final_content)}")
                await on_stream_chunk(final_content)

            # Get tool calls if present
            tool_calls = None
            if finish_reason == "tool_calls":
                tool_calls = tool_accumulator.get_tool_calls()
                if tool_calls:
                    logger.info(f"Accumulated {len(tool_calls)} tool calls")

            # Execute tool calls if present
            tool_results_list = None
            if tool_calls:
                logger.info(f"🔧 EXECUTING TOOLS: Found {len(tool_calls)} tool calls")
                for i, tool_call in enumerate(tool_calls):
                    logger.info(
                        f"   Tool {i+1}: {tool_call.get('function', {}).get('name', 'unknown')}"
                    )

                # Determine tool execution strategy
                tool_strategy = self._determine_tool_strategy(tool_calls)
                logger.info(f"🔧 TOOL STRATEGY: {tool_strategy}")

                tool_results_list = await self._execute_tool_calls(
                    tool_calls, context_provider
                )
                logger.info(
                    f"🔧 TOOL EXECUTION COMPLETE: {len(tool_results_list)} results"
                )

                # Don't append tool results to the response - they'll be handled separately
                # The AI will process them from the tool messages

            logger.info(
                f"🔄 RETURNING RESULT: response_length={len(full_response)}, reasoning_length={len(full_reasoning)}, tool_calls={len(tool_calls) if tool_calls else 0}"
            )

            # Apply postprocessing if we have a JSON response that might be wrapped in markdown
            processed_response = full_response
            if full_response and self._should_apply_postprocessing(full_response):
                processed_response = self._postprocess_response(full_response)
                if processed_response != full_response:
                    logger.debug("Applied postprocessing to clean response")

            # Extract usage data from the last chunk if available
            usage = None
            if last_chunk and hasattr(last_chunk, "usage") and last_chunk.usage:
                usage = last_chunk.usage
                logger.debug(f"Token usage: {usage}")

                # Record token usage if we have the necessary context
                if usage and self.agent_context:
                    try:
                        from mindswarm.core.token_usage_tracker import get_usage_tracker

                        tracker = get_usage_tracker()

                        # Extract token counts from usage data
                        prompt_tokens = usage.get("prompt_tokens", 0)
                        completion_tokens = usage.get("completion_tokens", 0)
                        reasoning_tokens = usage.get("reasoning_tokens", 0)
                        image_tokens = usage.get("image_tokens", 0)
                        cached_tokens = usage.get("cached_prompt_tokens", 0)
                        total_tokens = usage.get("total_tokens")

                        # Get agent and project IDs
                        agent_id = self.agent_context.get("agent_id", "unknown")
                        project_id = self.agent_context.get("project_id", "default")

                        # Record the usage
                        record = tracker.record_usage(
                            agent_id=agent_id,
                            project_id=project_id,
                            model=self.config.model_id,
                            provider=self.config.provider,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                            reasoning_tokens=reasoning_tokens,
                            image_tokens=image_tokens,
                            cached_tokens=cached_tokens,
                            total_tokens=total_tokens,
                            metadata={
                                "finish_reason": finish_reason,
                                "has_tool_calls": bool(tool_calls),
                                "used_structured_output": response_format is not None,
                            },
                        )
                        logger.info(
                            f"Recorded token usage: {record.usage.total} tokens (${record.cost:.4f})"
                        )

                    except Exception as e:
                        logger.warning(f"Failed to record token usage: {e}")

            # Complete reasoning trace if available
            if reasoning_trace:
                # Reasoning module was removed, skip trace completion
                # TODO: Re-enable when reasoning module is available
                # try:
                #     from ...reasoning import get_reasoning_trace_manager
                #     trace_manager = get_reasoning_trace_manager()
                #     trace_manager.complete_trace(
                #         reasoning_trace.trace_id,
                #         final_response=processed_response,
                #         token_usage=usage,
                #     )
                # except Exception as e:
                #     logger.debug(f"Could not complete reasoning trace: {e}")
                pass

            return {
                "response": processed_response,
                "reasoning": full_reasoning if full_reasoning else None,
                "reasoning_trace_id": (
                    getattr(reasoning_trace, "trace_id", None)
                    if reasoning_trace is not None
                    else None
                ),
                "finish_reason": finish_reason,
                "tool_calls": tool_calls,
                "tool_results": tool_results_list,  # Return the raw tool results
                "usage": usage,  # Include token usage data
                "error": None,
                "used_structured_output": response_format
                is not None,  # Track if structured output was used
            }

        except Exception as e:
            logger.exception("Error processing stream")

            # Complete reasoning trace with error if available
            if reasoning_trace:
                # TODO: Re-enable when reasoning module is available
                # try:
                #     from ...reasoning import get_reasoning_trace_manager
                #     trace_manager = get_reasoning_trace_manager()
                #     trace_manager.complete_trace(
                #         reasoning_trace.trace_id,
                #         final_response=full_response,
                #         error=str(e),
                #     )
                # except Exception as trace_error:
                #     logger.debug(
                #         f"Could not complete reasoning trace with error: {trace_error}"
                #     )
                pass

            return {
                "response": full_response if full_response else None,
                "reasoning": full_reasoning if full_reasoning else None,
                "reasoning_trace_id": (
                    getattr(reasoning_trace, "trace_id", None)
                    if reasoning_trace is not None
                    else None
                ),
                "finish_reason": "error",
                "tool_calls": None,
                "error": e,
            }

    async def _execute_tool_calls(
        self,
        tool_calls: list[dict[str, Any]],
        context_provider: ContextProvider | None = None,
    ) -> list[Any]:
        """
        Execute tool calls and return raw results.

        Args:
            tool_calls: List of tool call dictionaries

        Returns:
            List of raw tool results (preserving their original structure)
        """
        tool_registry = get_tool_registry()
        results = []

        # Log parallel tool execution in narrative style if multiple tools
        if (
            len(tool_calls) > 1
            and self.agent_context
            and self.agent_context.get("agent_id")
        ):
            narrative_logger = get_narrative_logger()
            # TODO: Add public API method to narrative logger for this
            # For now, using _write_line as no public method exists
            narrative_logger._write_line(
                self.agent_context["agent_id"],
                f"\n🔧🔧 Executing {len(tool_calls)} tools in parallel:",
                self.agent_context.get("agent_name"),
            )

        for i, tool_call in enumerate(tool_calls):
            try:
                # Extract tool call information
                tool_id = tool_call.get("id", "unknown")
                function_info = tool_call.get("function", {})
                tool_name = function_info.get("name")
                tool_args_str = function_info.get("arguments", "{}")

                logger.info(
                    f"🔧 EXECUTING TOOL {i+1}/{len(tool_calls)}: {tool_name} (ID: {tool_id})"
                )

                if not tool_name:
                    logger.error(f"Tool call {tool_id} missing function name")
                    results.append(
                        {"error": f"Missing function name for tool call {tool_id}"}
                    )
                    continue

                # Parse arguments
                try:
                    tool_args = json.loads(tool_args_str) if tool_args_str else {}
                    logger.info(f"   Args: {tool_args}")
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse arguments for tool {tool_name}: {e}")
                    results.append(
                        {"error": f"Invalid arguments for {tool_name}: {str(e)}"}
                    )
                    continue

                # Log tool use in narrative style if we have agent context
                if self.agent_context and self.agent_context.get("agent_id"):
                    narrative_logger = get_narrative_logger()

                    # If we have access to the context provider, update status from dynamic prompt
                    if (
                        hasattr(self, "_last_context_provider")
                        and self._last_context_provider
                    ):
                        if (
                            hasattr(
                                self._last_context_provider, "_dynamic_prompt_callback"
                            )
                            and self._last_context_provider._dynamic_prompt_callback
                        ):
                            try:
                                dynamic_prompt = (
                                    self._last_context_provider._dynamic_prompt_callback()
                                )
                                if dynamic_prompt:
                                    # Parse unread count from dynamic prompt (bit hacky but works)
                                    import re

                                    match = re.search(
                                        r"Unread Messages: (\d+)", dynamic_prompt
                                    )
                                    if match:
                                        # TODO: update_agent_status method not found in AgentNarrativeLogger
                                        # unread_count = int(match.group(1))
                                        # narrative_logger.update_agent_status(
                                        #     self.agent_context["agent_id"],
                                        #     unread_messages=unread_count,
                                        # )
                                        pass
                            except Exception:
                                pass

                    # Add tool index if multiple tools
                    purpose = ""
                    if len(tool_calls) > 1:
                        purpose = f"[{i+1}/{len(tool_calls)}]"
                    narrative_logger.log_tool_use(
                        self.agent_context["agent_id"],
                        tool_name,
                        purpose,
                        tool_args,
                        self.agent_context.get("agent_name"),
                    )

                # Get tool instance
                tool_instance = tool_registry.get_tool(tool_name)
                if not tool_instance:
                    logger.error(f"Tool {tool_name} not found in registry")
                    results.append({"error": f"Tool '{tool_name}' not found"})
                    continue

                # Execute tool
                start_time = asyncio.get_event_loop().time()
                logger.info("   🔄 Starting execution...")

                # Log detailed tool execution in narrative logger before execution
                if self.agent_context and self.agent_context.get("agent_id"):
                    logger.info(
                        f"🔧 TOOL ARGS for {tool_name}: {json.dumps(tool_args, indent=2)}"
                    )

                # Build context for tool execution
                from mindswarm.tools.tool_context import ToolContext

                if self.agent_context:
                    # Create ToolContext from agent context
                    tool_context = ToolContext.from_agent_context(self.agent_context)

                    # Add model information if available
                    if hasattr(self.config, "model_id") and self.config.model_id:
                        tool_context.model_name = self.config.model_id

                    # Debug logging
                    logger.debug(
                        f"Tool context being passed: agent_id={tool_context.agent_id}, user_email={tool_context.user_email}"
                    )
                else:
                    # Create minimal context
                    tool_context = ToolContext(agent_id="unknown")
                    if hasattr(self.config, "model_id") and self.config.model_id:
                        tool_context.model_name = self.config.model_id

                # Set the context on the tool before execution
                tool_instance.set_context(tool_context)

                # Execute the tool asynchronously (all tools are now async)
                tool_result = await tool_instance.execute_async(**tool_args)

                execution_time = asyncio.get_event_loop().time() - start_time
                logger.info(f"   ✅ Tool {tool_name} completed in {execution_time:.3f}s")

                # Log the raw tool result for debugging
                logger.info(
                    f"🔧 TOOL RESULT for {tool_name}: {json.dumps(tool_result, indent=2) if isinstance(tool_result, dict | list) else tool_result}"
                )

                # Log tool result in narrative style if we have agent context
                if self.agent_context and self.agent_context.get("agent_id"):
                    narrative_logger = get_narrative_logger()
                    # Check if tool result indicates an error
                    success = True
                    if (
                        isinstance(tool_result, dict)
                        and "error" in tool_result
                        and tool_result["error"]
                    ):
                        success = False
                    narrative_logger.log_tool_result(
                        self.agent_context["agent_id"],
                        tool_name,
                        success,
                        tool_result,
                        self.agent_context.get("agent_name"),
                    )

                    # Special handling for check_mail to log full mail contents
                    if (
                        tool_name == "check_mail"
                        and success
                        and isinstance(tool_result, dict)
                    ):
                        messages = tool_result.get("messages", [])
                        for msg in messages:
                            if isinstance(msg, dict):
                                from_addr = msg.get("from", "unknown")
                                subject = msg.get("subject", "no subject")
                                body = msg.get("body", "")

                                # Convert body to string if it's a dict
                                if isinstance(body, dict):
                                    body = json.dumps(body, indent=2)

                                narrative_logger.log_mail_received(
                                    self.agent_context["agent_id"],
                                    from_addr,
                                    subject,
                                    body,
                                    self.agent_context.get("agent_name"),
                                )

                # Return the raw tool result - no formatting, no conversion
                # The AI will receive exactly what the tool returned
                results.append(tool_result)

                logger.info(f"Tool {tool_name} executed successfully")

            except Exception as e:
                logger.exception(f"Error executing tool call {tool_call}: {e}")
                tool_name = tool_call.get("function", {}).get("name", "unknown")

                # Log error in narrative style if we have agent context
                if self.agent_context and self.agent_context.get("agent_id"):
                    narrative_logger = get_narrative_logger()
                    narrative_logger.log_tool_result(
                        self.agent_context["agent_id"],
                        tool_name,
                        False,  # failure
                        str(e),
                        self.agent_context.get("agent_name"),
                    )

                results.append({"error": f"Failed to execute {tool_name}: {str(e)}"})

        return results

    def _should_apply_postprocessing(self, response: str) -> bool:
        """
        Check if postprocessing should be applied to clean markdown wrappers.

        Args:
            response: The AI response string

        Returns:
            True if response appears to be JSON wrapped in markdown
        """
        if not response:
            return False

        # Check if response starts with markdown code block
        response_stripped = response.strip()
        return response_stripped.startswith("```json") or response_stripped.startswith(
            "```"
        )

    def _postprocess_response(self, response: str) -> str:
        """
        Apply postprocessing to clean markdown wrappers from JSON responses.

        Args:
            response: The AI response string

        Returns:
            Cleaned response with markdown wrappers removed
        """
        try:
            # Use the same regex pattern as clean_backtick_wrapper
            cleaned = re.sub(
                r"^```[a-zA-Z]*\n?(.*)\n?```$", r"\1", response.strip(), flags=re.DOTALL
            )

            # Validate it's valid JSON after cleaning
            try:
                json.loads(cleaned)
                logger.debug("Successfully cleaned markdown wrapper from JSON response")
                return cleaned
            except json.JSONDecodeError:
                # If it's not valid JSON after cleaning, return original
                logger.debug("Cleaned response is not valid JSON, returning original")
                return response

        except Exception as e:
            logger.error(f"Error in postprocessing response: {e}")
            return response

    async def _store_messages_atomically(
        self,
        context_provider: ContextProvider,
        user_message: str | None,
        response_data: dict[str, Any],
    ) -> None:
        """
        Store user message, assistant response, and tool results atomically.

        Args:
            context_provider: Context provider for storing messages
            user_message: The user message to store (can be None if already stored)
            response_data: The AI response data containing tool calls and results
        """
        # Store user message if provided
        if user_message:
            user_msg = {"role": "user", "content": user_message}
            context_provider.store_message(user_msg)
            logger.info("✅ ATOMIC: Stored user message")

        # Store assistant message
        assistant_message = {"role": "assistant"}

        # Handle content and reasoning
        if response_data.get("response"):
            assistant_message["content"] = response_data["response"]
        elif response_data.get("reasoning"):
            assistant_message["content"] = response_data["reasoning"]
        elif response_data.get("tool_calls"):
            # If only tool calls, no content needed
            pass

        # Store reasoning separately if available
        if response_data.get("reasoning"):
            assistant_message["reasoning"] = response_data["reasoning"]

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

    def _extract_agent_state(self, response: str) -> tuple[str, str]:
        """
        Extract agent state marker from response and return cleaned response.

        Looks for pattern: ~~__ AGENT_STATE: (CONTINUE|IDLE) __~~

        Args:
            response: The AI response text

        Returns:
            Tuple of (cleaned_response, state) where state is 'CONTINUE' or 'IDLE'
        """
        if not response:
            # Empty response (common for tool-only responses) - default to IDLE without warning
            return response, "IDLE"

        # Pattern to match the agent state marker
        pattern = r"~~__ AGENT_STATE: (CONTINUE|IDLE) __~~"
        match = re.search(pattern, response, re.IGNORECASE)

        if match:
            state = match.group(1).upper()  # Normalize to uppercase
            # Remove the marker from the response
            cleaned = response.replace(match.group(0), "").rstrip()
            logger.debug(f"Extracted agent state: {state}")
            return cleaned, state

        # No marker found - only warn if response has substantial content
        # Short responses like "Checking..." or single words are likely from tool responses
        if len(response.strip()) > 50:  # Only warn for responses with real content
            logger.warning(
                f"⚠️ No agent state marker found in response! Response preview: {response[:100]}... Defaulting to IDLE"
            )

            # Only log to narrative logger for substantial responses
            if (
                hasattr(self, "agent_context")
                and self.agent_context
                and self.agent_context.get("agent_id")
            ):
                narrative_logger = get_narrative_logger()
                narrative_logger._write_line(
                    self.agent_context["agent_id"],
                    "\n⚠️ WARNING: No agent state marker found! Defaulting to IDLE",
                    self.agent_context.get("agent_name"),
                )
        else:
            # Short response, likely from tool processing - debug only
            logger.debug(
                f"No state marker in short response ({len(response)} chars): {response.strip()}"
            )

        return response, "IDLE"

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
        """
        Get a continuation response after tool calls.

        This helper method avoids recreating the stream function on each iteration.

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
        params = {**self.config.__dict__, **generation_params}
        stream = await self.ai_service.stream_chat_completion(
            messages=messages, tools=tools, response_format=response_format, **params
        )

        if timeout:
            return await asyncio.wait_for(
                self._process_stream(
                    stream, on_stream_chunk, response_format, context_provider
                ),
                timeout=timeout,
            )
        else:
            return await self._process_stream(
                stream, on_stream_chunk, response_format, context_provider
            )

    def _extract_and_update_agent_state(
        self, response_data: dict[str, Any], result: dict[str, Any], log_prefix: str
    ) -> None:
        """
        Extract agent state from response and update both response_data and result.

        Handles both tool-only responses and text responses with state markers.

        Args:
            response_data: The response data dictionary to update
            result: The result dictionary to update
            log_prefix: Prefix for logging (e.g., "AGENT STATE" or "CONTINUATION AGENT STATE")
        """
        # Check if this is a tool-only response first
        if response_data.get("tool_calls"):
            # Tool-only response - default to IDLE without warning
            response_data["agent_state"] = "IDLE"
            result["agent_state"] = "IDLE"
            logger.debug(f"{log_prefix}: Tool-only response, no agent state to extract")
        elif response_data.get("response"):
            # Has text response - extract state
            cleaned_response, agent_state = self._extract_agent_state(
                response_data["response"]
            )
            response_data["response"] = cleaned_response
            response_data["agent_state"] = agent_state
            result["response"] = cleaned_response
            result["agent_state"] = agent_state
            logger.info(f"🤖 {log_prefix}: {agent_state}")

            # Log to narrative logger if we have agent context
            if self.agent_context and self.agent_context.get("agent_id"):
                narrative_logger = get_narrative_logger()
                agent_id = self.agent_context["agent_id"]
                agent_name = self.agent_context.get("agent_name")

                # Log the state decision
                if agent_state == "CONTINUE":
                    narrative_logger._write_line(
                        agent_id, "\n🔄 Agent wants to CONTINUE processing", agent_name
                    )
                else:
                    narrative_logger._write_line(
                        agent_id, "\n💤 Agent chose to go IDLE", agent_name
                    )

    async def _validate_context_size(
        self, messages: list[dict[str, Any]], context_provider: ContextProvider | None
    ) -> None:
        """
        Validate context size before making API request.

        Checks if the context size is within model limits and logs warnings
        if approaching or exceeding limits.

        Args:
            messages: The messages that will be sent to the AI
            context_provider: The context provider (may be None for stateless calls)
        """
        try:
            # Only validate if we have a context provider with get_messages capability
            if not context_provider or not hasattr(context_provider, "get_messages"):
                return

            # Import here to avoid circular imports
            from ...context.context_size_manager import get_context_size_manager
            from ...context.unified_context import UnifiedContext

            # Check if the context provider has a UnifiedContext
            if hasattr(context_provider, "_context") and isinstance(
                context_provider._context, UnifiedContext
            ):
                context = context_provider._context
                size_manager = get_context_size_manager()

                # Get model info from config
                model_id = self.config.model_id
                provider = getattr(self.config, "provider", "openrouter")

                # Check context size
                is_ok, warning_message = size_manager.check_context_before_request(
                    context, model_id, provider
                )

                # Get size info for logging
                size_info = size_manager.get_context_size_info(
                    context, model_id, provider
                )

                # Log to narrative logger if available
                if (
                    hasattr(self, "agent_context")
                    and self.agent_context
                    and self.agent_context.get("agent_id")
                ):
                    from ...core.logging import get_narrative_logger

                    narrative_logger = get_narrative_logger()

                    # Always log context size info to narrative
                    narrative_logger._write_line(
                        self.agent_context["agent_id"],
                        f"📊 Context: {size_info.estimated_tokens} tokens ({size_info.usage_percentage:.1f}% of {size_info.model_context_limit})",
                        self.agent_context.get("agent_name"),
                    )

                    # Log warnings and errors
                    if warning_message:
                        if is_ok:
                            # Warning - approaching limit
                            narrative_logger._write_line(
                                self.agent_context["agent_id"],
                                f"⚠️  CONTEXT WARNING: {warning_message}",
                                self.agent_context.get("agent_name"),
                            )
                        else:
                            # Error - over limit
                            narrative_logger._write_line(
                                self.agent_context["agent_id"],
                                f"🚨 CONTEXT ERROR: {warning_message}",
                                self.agent_context.get("agent_name"),
                            )

                # Also log to structured logger
                if warning_message:
                    if is_ok:
                        logger.warning(f"Context size warning: {warning_message}")
                    else:
                        logger.error(f"Context size error: {warning_message}")

                logger.debug(
                    f"Context validation: {size_info.estimated_tokens} tokens "
                    f"({size_info.usage_percentage:.1f}% of {size_info.model_context_limit})"
                )

        except Exception as e:
            # Don't fail the request due to context size validation errors
            logger.debug(f"Context size validation failed: {e}")
