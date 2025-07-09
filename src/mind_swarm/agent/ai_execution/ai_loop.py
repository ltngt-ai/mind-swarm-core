"""AI Loop - Handles agent conversation flow with tool execution."""

import json
import re
from collections.abc import Callable
from typing import Any

from mind_swarm.core.logging import get_logger
from mind_swarm.tools.tool_context import ToolContext
from mind_swarm.tools.tool_registry import get_tool_registry

logger = get_logger(__name__)


# Constants for context management
DEFAULT_MAX_CONTEXT_TOKENS = 128000  # Conservative default
SAFETY_MARGIN_TOKENS = 1000  # Reserve tokens for system prompts and responses


class AILoop:
    """Simple AI loop that handles the core conversation flow."""

    def __init__(self, config: Any, ai_service: Any, agent_context: dict[str, Any]):
        """Initialize with minimal dependencies."""
        self.config = config
        self.ai_service = ai_service
        self.agent_context = agent_context
        self.tool_registry = get_tool_registry()

        # Token tracking
        self.total_tokens_used = 0
        self.total_cost = 0.0

        # Context management
        self.max_context_tokens = getattr(
            config, "max_context_tokens", DEFAULT_MAX_CONTEXT_TOKENS
        )

        # Tool state overrides
        self.tool_state_overrides = {
            "check_mail": "CONTINUE"  # Always continue after check_mail
        }

        # Cache for tool definition sizes
        self._tools_char_cache: dict[int, int] = {}

    @property
    def uses_traditional_prompts(self) -> bool:
        """Whether this AI loop uses traditional system prompts.

        DSPy and M-Brain agents use prompts differently, so they should
        override this to return False.
        """
        return True

    async def process_with_context(
        self,
        message: str,
        context_provider: Any,
        on_stream_chunk: Callable[[str], Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        store_messages: bool = True,
        response_format: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Process a message through the AI loop until WAIT_FOR_MAIL state."""

        logger.debug(
            f"AI Loop: Processing message: {message[:100] if message else '(empty)'}..."
        )

        # Get conversation history
        messages = await context_provider.retrieve_messages()

        # Add the user message if store_messages is True
        if store_messages and message:
            context_provider.store_message({"role": "user", "content": message})
            messages.append({"role": "user", "content": message})

        # Use provided tools or get all tools
        if tools is None:
            tools = self.tool_registry.get_all_tool_definitions()

        # Context validation - estimate current context size
        estimated_tokens = self._estimate_context_tokens(messages, tools)
        if estimated_tokens > self.max_context_tokens - SAFETY_MARGIN_TOKENS:
            logger.warning(
                f"Context size ({estimated_tokens} tokens) approaching limit ({self.max_context_tokens})"
            )
            # Could implement context pruning here in the future

        # Main loop - continue until WAIT_FOR_MAIL
        agent_state = "CONTINUE"
        final_response = ""
        iteration = 0
        max_iterations = 100
        iteration_tokens = 0
        iteration_cost = 0.0

        logger.debug("Starting main loop...")
        while agent_state != "WAIT_FOR_MAIL" and iteration < max_iterations:
            iteration += 1
            logger.debug(f"\n--- ITERATION {iteration} ---")
            logger.debug(f"Current state: {agent_state}")
            logger.debug(f"Message count: {len(messages)}")

            # Make API call
            logger.debug("Calling AI...")
            logger.debug(f"Sending {len(messages)} messages to API")
            # Log last 3 messages for debugging
            for i, msg in enumerate(messages[-3:]):
                logger.debug(
                    f"  Message {len(messages)-3+i}: role={msg.get('role')}, content={msg.get('content', '')[:100]}..."
                )
            response = await self._call_ai(messages, tools, on_stream_chunk, **kwargs)
            logger.debug(
                f"AI response: has_content={bool(response.get('content'))}, has_tools={bool(response.get('tool_calls'))}, finish_reason={response.get('finish_reason')}"
            )

            # Track token usage
            if response.get("usage"):
                usage = response["usage"]
                tokens = usage.get("total_tokens", 0)
                iteration_tokens += tokens
                self.total_tokens_used += tokens

                # Estimate cost (using rough approximation)
                cost = self._estimate_cost(
                    usage, kwargs.get("model", self.config.model_id)
                )
                iteration_cost += cost
                self.total_cost += cost

                # Log to narrative
                if self.agent_context.get("narrative_logger"):
                    self.agent_context["narrative_logger"]._write_line(
                        self.agent_context.get("agent_id", "unknown"),
                        f"📊 Tokens: {tokens} (Total session: {self.total_tokens_used})",
                        None,
                    )

            if response.get("error"):
                logger.error(f"AI returned error: {response['error']}")
                return {"error": response["error"], "agent_state": "WAIT_FOR_MAIL"}

            # Check if we got tool calls
            if response.get("tool_calls"):
                logger.debug(
                    f"Got {len(response['tool_calls'])} tool calls: {[tc['function']['name'] for tc in response['tool_calls']]}"
                )
                logger.debug(
                    f"Complete tool_calls array: {json.dumps(response['tool_calls'], indent=2)}"
                )

                # Store assistant message with tool calls
                assistant_msg = {
                    "role": "assistant",
                    "content": response.get("content", ""),
                    "tool_calls": response["tool_calls"],
                }
                context_provider.store_message(assistant_msg)
                messages.append(assistant_msg)
                logger.debug(
                    f"Stored assistant message with tool calls: {json.dumps(assistant_msg, indent=2)}"
                )

                # Log to narrative that we're making tool calls
                if self.agent_context.get("narrative_logger"):
                    # Log the assistant's response (even if empty)
                    content = response.get("content", "")
                    if content:
                        self.agent_context["narrative_logger"].log_agent_monologue(
                            self.agent_context.get("agent_id", "unknown"), content
                        )
                    # Log that we're making tool calls
                    self.agent_context["narrative_logger"]._write_line(
                        self.agent_context.get("agent_id", "unknown"),
                        f"\n🔧 Making {len(response['tool_calls'])} tool calls",
                        None,
                    )

                # Execute tools
                for i, tool_call in enumerate(response["tool_calls"]):
                    tool_name = tool_call["function"]["name"]
                    logger.debug(
                        f"Executing tool {i+1}/{len(response['tool_calls'])}: {tool_name}"
                    )

                    # Log tool use to narrative
                    if self.agent_context.get("narrative_logger"):
                        try:
                            args_str = (
                                tool_call["function"].get("arguments", "{}") or "{}"
                            )
                            args = json.loads(args_str) if args_str else {}
                        except json.JSONDecodeError:
                            args = {}
                        self.agent_context["narrative_logger"].log_tool_use(
                            self.agent_context.get("agent_id", "unknown"),
                            tool_name,
                            "",  # No specific purpose
                            args,
                            None,  # No raw args
                        )

                    tool_result = await self._execute_tool(tool_call)
                    logger.debug(f"Tool result: {json.dumps(tool_result)[:200]}...")

                    # Log tool result to narrative
                    if self.agent_context.get("narrative_logger"):
                        success = (
                            tool_result.get("status") == "success"
                            if isinstance(tool_result, dict)
                            else True
                        )
                        self.agent_context["narrative_logger"].log_tool_result(
                            self.agent_context.get("agent_id", "unknown"),
                            tool_name,
                            success,
                            tool_result,
                            None,  # No agent name
                        )

                    # Store tool result
                    tool_msg = {
                        "role": "tool",
                        "tool_call_id": tool_call.get("id"),
                        "name": tool_call["function"]["name"],  # Add the tool name
                        "content": json.dumps(tool_result),
                    }
                    logger.debug(
                        f"Storing tool result message: {json.dumps(tool_msg)[:200]}..."
                    )
                    context_provider.store_message(tool_msg)
                    messages.append(tool_msg)
                    logger.debug(f"Messages after tool result: {len(messages)} total")

                # Add empty user message (OpenAI protocol)
                logger.debug("Adding empty user message for continuation")
                empty_msg = {"role": "user", "content": ""}
                context_provider.store_message(empty_msg)  # Store it!

                # IMPORTANT: Get fresh messages from context to ensure consistency
                messages = await context_provider.retrieve_messages()
                logger.debug(
                    f"Retrieved fresh messages from context: {len(messages)} total"
                )

                # Check for tool state overrides
                tools_executed = [
                    tc["function"]["name"] for tc in response["tool_calls"]
                ]
                override_state = None
                for tool_name in tools_executed:
                    if tool_name in self.tool_state_overrides:
                        override_state = self.tool_state_overrides[tool_name]
                        logger.debug(
                            f"Tool {tool_name} has state override: {override_state}"
                        )
                        break

                # Force CONTINUE state after tools
                agent_state = override_state or "CONTINUE"
                logger.debug(f"Set state to {agent_state} after tools")

            else:
                # Regular message response
                content = response.get("content", "")
                logger.debug(f"Got regular message response, length: {len(content)}")
                logger.debug(f"Response content: {content[:200]}...")

                # Extract state from response
                content, agent_state = self._extract_state(content)
                logger.debug(
                    f"State extraction: found state={agent_state}, cleaned content length={len(content)}"
                )

                # Store assistant response
                assistant_msg = {"role": "assistant", "content": content}
                context_provider.store_message(assistant_msg)
                messages.append(assistant_msg)
                logger.debug(
                    f"Stored assistant message, total messages now: {len(messages)}"
                )

                final_response = content

                # Log the state for visibility
                logger.debug(f"Agent state after extraction: {agent_state}")
                if self.agent_context.get("narrative_logger"):
                    # Log the actual response first
                    self.agent_context["narrative_logger"].log_agent_monologue(
                        self.agent_context.get("agent_id", "unknown"), content
                    )
                    # Then log state info using internal method
                    self.agent_context["narrative_logger"]._write_line(
                        self.agent_context.get("agent_id", "unknown"),
                        f"\n🏷️ Agent chose state: {agent_state}",
                        None,
                    )

        logger.debug("\n=== SIMPLE AI LOOP COMPLETE ===")
        logger.debug(f"Final response: {final_response[:100]}...")
        logger.debug(f"Final state: {agent_state}")
        logger.debug(f"Total iterations: {iteration}")
        logger.debug(f"Tokens used: {iteration_tokens}")
        logger.debug(f"Estimated cost: ${iteration_cost:.4f}")
        logger.debug("=" * 80)

        return {
            "response": final_response,
            "agent_state": agent_state,
            "iterations": iteration,
            "finish_reason": "stop",
            "error": None,
            "usage": {
                "total_tokens": iteration_tokens,
                "estimated_cost": iteration_cost,
                "session_total_tokens": self.total_tokens_used,
                "session_total_cost": self.total_cost,
            },
        }

    async def _call_ai(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        on_stream_chunk: Callable[[str], Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Make a single API call and return the response."""
        try:
            # Stream the response
            # Get generation params from config or kwargs
            temperature = kwargs.get("temperature", 0.7)
            max_tokens = kwargs.get("max_tokens", None)

            stream = self.ai_service.stream_chat_completion(
                messages=messages,
                tools=tools,
                model=self.config.model_id,
                temperature=temperature,
                max_tokens=max_tokens,
            )

            # Process the stream
            content = ""
            tool_calls: list[dict[str, Any]] = []
            finish_reason = None

            chunk_count = 0
            async for chunk in stream:
                chunk_count += 1

                # Handle content
                if chunk.delta_content:
                    content += chunk.delta_content
                    if on_stream_chunk:
                        on_stream_chunk(chunk.delta_content)

                # Handle tool calls - chunks contain delta_tool_call_part
                if chunk.delta_tool_call_part:
                    tc_part = chunk.delta_tool_call_part
                    logger.debug(f"Chunk {chunk_count}: Got tool call part: {tc_part}")

                    # Handle list of tool calls
                    if isinstance(tc_part, list):
                        logger.debug(
                            f"Tool call part is a list with {len(tc_part)} items"
                        )
                        for tc in tc_part:
                            if isinstance(tc, dict):
                                index = tc.get("index", 0)

                                # Check if this is a new tool call or an update
                                if tc.get("id") and tc.get("function", {}).get("name"):
                                    # New tool call with ID and name
                                    logger.debug(
                                        f"Adding new tool call: {tc['function']['name']}"
                                    )
                                    tool_calls.append(
                                        {
                                            "id": tc.get(
                                                "id", f"tool_{len(tool_calls)}"
                                            ),
                                            "type": tc.get("type", "function"),
                                            "function": tc["function"],
                                        }
                                    )
                                elif (
                                    tc.get("function", {}).get("arguments") is not None
                                ):
                                    # Update to existing tool call (just arguments)
                                    if index < len(tool_calls):
                                        logger.debug(
                                            f"Updating arguments for tool call {index}"
                                        )
                                        tool_calls[index]["function"][
                                            "arguments"
                                        ] += tc["function"]["arguments"]
                                    else:
                                        logger.warning(
                                            f"Got arguments update for non-existent tool call {index}"
                                        )
                                else:
                                    logger.debug(
                                        f"Skipping incomplete tool call item: {tc}"
                                    )
                    else:
                        logger.debug(f"Unknown tool call part type: {type(tc_part)}")

                # Track finish reason
                if chunk.finish_reason:
                    finish_reason = chunk.finish_reason
                    logger.debug(f"Got finish reason: {finish_reason}")

                # Extract usage if available (usually in the last chunk)
                if chunk.usage:
                    usage = chunk.usage
                    logger.debug(f"Token usage: {usage}")

            logger.debug(
                f"Stream complete. Total chunks: {chunk_count}, tool_calls: {len(tool_calls)}"
            )

            return {
                "content": content,
                "tool_calls": tool_calls if tool_calls else None,
                "finish_reason": finish_reason,
                "usage": usage if "usage" in locals() else None,
            }

        except Exception as e:
            logger.error(f"AI call failed: {e}")
            return {"error": str(e)}

    async def _execute_tool(self, tool_call: dict[str, Any]) -> dict[str, Any]:
        """Execute a single tool call."""
        try:
            func_name = tool_call.get("function", {}).get("name")
            args_str = tool_call.get("function", {}).get("arguments", "{}")

            # Parse arguments
            try:
                # Handle empty string arguments
                if not args_str or args_str == "":
                    args = {}
                else:
                    args = json.loads(args_str)
            except json.JSONDecodeError:
                return {
                    "status": "error",
                    "error": f"Invalid JSON arguments: {args_str}",
                }

            # Get tool from registry
            tool_def = self.tool_registry.get_tool(func_name)
            if not tool_def:
                return {"status": "error", "error": f"Unknown tool: {func_name}"}

            # Execute the tool
            logger.debug(f"Executing tool: {func_name}")
            execute_fn = tool_def.get("execute_async")
            if execute_fn:
                # Convert agent context to tool context
                tool_context = ToolContext.from_agent_context(self.agent_context)
                result = await execute_fn(tool_context, **args)
            else:
                result = {"status": "error", "error": "Tool has no execute function"}

            return result  # type: ignore[no-any-return]

        except Exception as e:
            logger.error(f"Tool execution failed: {e}")
            return {"status": "error", "error": str(e)}

    def _extract_state(self, response: str) -> tuple[str, str]:
        """Extract agent state from response."""
        logger.debug(f"Extracting state from response of length {len(response)}")

        if not response:
            logger.debug("Empty response, defaulting to WAIT_FOR_MAIL")
            return response, "WAIT_FOR_MAIL"

        # Look for state marker
        pattern = r"~~__\s*AGENT_STATE:\s*(CONTINUE|WAIT_FOR_MAIL)\s*__~~"
        match = re.search(pattern, response, re.IGNORECASE)

        if match:
            state = match.group(1).upper()
            logger.debug(f"Found state marker: {state}")
            # Remove the marker from response
            cleaned = re.sub(pattern, "", response, flags=re.IGNORECASE).rstrip()
            return cleaned, state

        # Default to WAIT_FOR_MAIL if no marker found
        logger.debug("No state marker found, defaulting to WAIT_FOR_MAIL")
        return response, "WAIT_FOR_MAIL"

    def _estimate_context_tokens(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> int:
        """Estimate token count for messages and tools."""
        # Simple estimation: ~4 characters per token
        total_chars = 0

        # Count message content
        for msg in messages:
            content = msg.get("content", "")
            total_chars += len(str(content))

            # Add extra for role and tool calls
            total_chars += 20  # role overhead
            if msg.get("tool_calls"):
                total_chars += len(json.dumps(msg["tool_calls"]))

        # Count tool definitions using cache
        if tools:
            # Use id(tools) as cache key - assumes tools list is reused
            tools_id = id(tools)
            if tools_id not in self._tools_char_cache:
                # Only serialize if not cached
                self._tools_char_cache[tools_id] = len(json.dumps(tools))
            total_chars += self._tools_char_cache[tools_id]

        # Rough estimate: 4 characters per token
        return total_chars // 4

    def _estimate_cost(self, usage: dict[str, Any], model: str) -> float:
        """Estimate cost based on token usage and model."""
        # Rough pricing estimates ($ per 1M tokens)
        model_pricing = {
            "gemini-2.0-flash": {"input": 0.075, "output": 0.3},
            "gemini-2.5-flash": {"input": 0.125, "output": 0.5},
            "gemini-1.5-flash": {"input": 0.075, "output": 0.3},
            "claude-3-haiku": {"input": 0.25, "output": 1.25},
            "claude-3-5-haiku": {"input": 1.0, "output": 5.0},
            "gpt-4o-mini": {"input": 0.15, "output": 0.6},
        }

        # Default pricing if model not found
        default_pricing = {"input": 0.5, "output": 1.5}

        # Find pricing for model
        pricing = default_pricing
        for model_key in model_pricing:
            if model_key in model.lower():
                pricing = model_pricing[model_key]
                break

        # Calculate cost
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)

        input_cost = (input_tokens / 1_000_000) * pricing["input"]
        output_cost = (output_tokens / 1_000_000) * pricing["output"]

        return input_cost + output_cost  # type: ignore[no-any-return]
