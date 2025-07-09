"""DSPy-based AI loop implementation."""

import json
import re
from collections.abc import Callable
from typing import Any

import dspy

from mind_swarm.agent.ai_execution.ai_loop import AILoop
from mind_swarm.core.logging import get_logger

from .base_modules import ComposableReActModule
from .module_registry import get_dspy_module_registry
from .modules import MindSwarmReActModule

logger = get_logger(__name__)


class DSPyAILoop(AILoop):
    """AI loop implementation using DSPy ReAct modules."""

    def __init__(self, config: Any, ai_service: Any, agent_context: dict[str, Any]):
        """Initialize DSPy AI loop."""
        super().__init__(config, ai_service, agent_context)

        # Initialize DSPy if not already configured
        self._ensure_dspy_configured()

        # Extract agent info
        self.agent_role = self._extract_agent_role(agent_context)
        self.agent_type = agent_context.get("agent_type", "unknown")
        logger.info(f"DSPyAILoop initialized with agent_type: {self.agent_type}")

        # Get module registry and load agent-specific modules
        self.module_registry = get_dspy_module_registry()
        self._load_agent_modules()

        # Create ReAct module (composable or standard)
        self.react_module = self._create_react_module()

        logger.info(f"Initialized DSPy AI loop for {self.agent_type} agent")

    @property
    def uses_traditional_prompts(self) -> bool:
        """DSPy agents don't use traditional system prompts."""
        return False

    def _ensure_dspy_configured(self) -> None:
        """Ensure DSPy is configured with appropriate LM."""
        try:
            # Always reconfigure DSPy with the agent's model
            # Use the agent's configured model
            model_name = self.config.model_id

            # Ensure OpenRouter prefix for OpenRouter models
            if self.config.provider == "openrouter" and not model_name.startswith(
                "openrouter/"
            ):
                model_name = f"openrouter/{model_name}"

            logger.info(f"Configuring DSPy with model: {model_name}")

            # Create DSPy LM directly with the agent's configuration
            import os

            lm = dspy.LM(
                model=model_name,
                api_base="https://openrouter.ai/api/v1",
                api_key=self.config.api_key or os.getenv("OPENROUTER_API_KEY"),
                max_tokens=self.config.max_tokens or 4096,
                temperature=self.config.temperature,
            )

            # Log current DSPy state before reconfiguring
            if dspy.settings.lm:
                logger.info(
                    f"DSPy was already configured with model: {getattr(dspy.settings.lm, 'model', 'unknown')}"
                )

            dspy.configure(lm=lm)
            logger.info(f"Reconfigured DSPy for AI loop with model: {model_name}")
            logger.info(f"DSPy LM after config: {lm.model}")
        except Exception as e:
            logger.error(f"Failed to configure DSPy: {e}")
            raise RuntimeError(f"DSPy must be configured for DSPyAILoop: {e}") from e

    def _extract_agent_role(self, agent_context: dict[str, Any]) -> str:
        """Extract agent role description from context."""
        # Try to get from system prompt or agent type
        system_prompt = agent_context.get("system_prompt", "")
        agent_type = agent_context.get("agent_type", "agent")

        # Extract role section from system prompt if available
        role_match = re.search(
            r"## YOUR ROLE.*?\n(.*?)(?=##|\Z)", system_prompt, re.DOTALL
        )
        if role_match:
            return role_match.group(1).strip()

        # Default role description
        return f"You are a {agent_type} agent in the Mind-Swarm system"

    def _load_agent_modules(self) -> None:
        """Load agent-specific modules from registry."""
        # Get runtime paths from settings
        try:
            from mind_swarm.core.settings import get_settings

            settings = get_settings()
            for path in settings.runtime_paths:
                self.module_registry.add_runtime_path(path)
        except Exception as e:
            logger.warning(f"Could not load runtime paths from settings: {e}")

        # Load modules from runtime
        self.module_registry.load_modules_from_runtime()

    def _create_react_module(self) -> Any:
        """Create ReAct module with agent-specific components."""
        # Get modules for this agent type
        logger.info(f"Looking for modules for agent type: {self.agent_type}")
        modules = self.module_registry.get_modules_for_agent(self.agent_type)
        logger.info(f"Found {len(modules)} modules for {self.agent_type}")

        if not modules:
            # Use standard module if no agent-specific modules
            logger.debug(
                f"No specific modules for {self.agent_type}, using standard ReAct"
            )
            return MindSwarmReActModule()

        # Build composable module
        logger.info(
            f"Building composable ReAct with {len(modules)} modules for {self.agent_type}"
        )

        task_completion_module = None
        state_transition_module = None
        response_enhancer_module = None

        # Find specialized modules
        for module_info in modules:
            instance = module_info.get_instance()

            # Check module type
            from .base_modules import (
                AgentResponseEnhancerModule,
                AgentStateTransitionModule,
                AgentTaskCompletionModule,
            )

            if isinstance(instance, AgentTaskCompletionModule):
                task_completion_module = instance
                logger.debug(f"Using task completion module: {module_info.module_id}")
            elif isinstance(instance, AgentStateTransitionModule):
                state_transition_module = instance
                logger.debug(f"Using state transition module: {module_info.module_id}")
            elif isinstance(instance, AgentResponseEnhancerModule):
                response_enhancer_module = instance
                logger.debug(f"Using response enhancer module: {module_info.module_id}")

        # Create composable module
        return ComposableReActModule(
            task_completion_module=task_completion_module,
            state_transition_module=state_transition_module,
            response_enhancer_module=response_enhancer_module,
        )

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
        """Process a message using DSPy ReAct loop."""

        logger.debug(
            f"DSPy AI Loop: Processing message: {message[:100] if message else '(empty)'}..."
        )

        # Always ensure DSPy is configured with the agent's model before processing
        self._ensure_dspy_configured()

        # Get conversation history
        messages = await context_provider.retrieve_messages()

        # Add the user message if store_messages is True
        if store_messages and message:
            context_provider.store_message({"role": "user", "content": message})
            messages.append({"role": "user", "content": message})

        # Use provided tools or get all tools
        if tools is None:
            tools = self.tool_registry.get_all_tool_definitions()

        # Get current context from agent
        current_context = self.agent_context.get("current_task", "Process user request")

        # Main loop - continue until WAIT_FOR_MAIL
        agent_state = "CONTINUE"
        final_response = ""
        iteration = 0
        max_iterations = 20  # Lower limit for DSPy to avoid excessive reasoning
        iteration_tokens = 0

        logger.debug("Starting DSPy ReAct loop...")

        # Log available tools to narrative (only once)
        if self.agent_context.get("narrative_logger"):
            # Debug: log first tool structure
            if tools and len(tools) > 0:
                logger.debug(f"First tool structure: {tools[0]}")

            # Tools might be in OpenAI format with function.name or have id field
            tool_names = []
            for t in tools:
                if isinstance(t, dict):
                    if "function" in t and "name" in t["function"]:
                        tool_names.append(t["function"]["name"])
                    elif "id" in t:
                        tool_names.append(t["id"])
                    elif "name" in t:
                        tool_names.append(t["name"])
                    else:
                        tool_names.append("unknown")

            self.agent_context["narrative_logger"]._write_line(
                self.agent_context.get("agent_id", "unknown"),
                f"🔨 Available tools ({len(tools)}): {', '.join(tool_names)}",
                None,
            )

        while agent_state != "WAIT_FOR_MAIL" and iteration < max_iterations:
            iteration += 1
            logger.debug(f"\n--- DSPy ITERATION {iteration} ---")
            logger.debug(f"Current state: {agent_state}")

            # Log to narrative
            if self.agent_context.get("narrative_logger"):
                self.agent_context["narrative_logger"]._write_line(
                    self.agent_context.get("agent_id", "unknown"),
                    f"🧠 DSPy ReAct iteration {iteration}",
                    None,
                )

            try:
                # Execute ReAct module
                result = self.react_module(
                    agent_role=self.agent_role,
                    messages=messages,
                    tools=tools,
                    current_context=current_context,
                    agent_type=self.agent_type,
                )

                logger.debug(f"DSPy result type: {result.get('type')}")
                logger.debug(f"DSPy reasoning: {result.get('reasoning', '')[:200]}...")

                # Log detailed DSPy reasoning to narrative
                if self.agent_context.get("narrative_logger") and result.get(
                    "reasoning"
                ):
                    self.agent_context["narrative_logger"]._write_line(
                        self.agent_context.get("agent_id", "unknown"),
                        f"\n🤔 DSPy Reasoning:\n{result.get('reasoning', 'No reasoning provided')}",
                        None,
                    )

                # Track approximate token usage (rough estimate)
                reasoning_tokens = len(result.get("reasoning", "")) // 4
                iteration_tokens += reasoning_tokens
                self.total_tokens_used += reasoning_tokens

                # Handle result based on type
                if result["type"] == "tool_calls":
                    # Execute tool calls
                    tool_calls = result["tool_calls"]
                    logger.debug(f"Got {len(tool_calls)} tool calls from DSPy")

                    # Log tool selection to narrative
                    if self.agent_context.get("narrative_logger") and tool_calls:
                        for tc in tool_calls:
                            tool_name = tc.get("function", {}).get("name", "unknown")
                            tool_args = tc.get("function", {}).get("arguments", "{}")
                            self.agent_context["narrative_logger"]._write_line(
                                self.agent_context.get("agent_id", "unknown"),
                                f"🔧 DSPy selected tool: {tool_name}",
                                None,
                            )
                            self.agent_context["narrative_logger"]._write_line(
                                self.agent_context.get("agent_id", "unknown"),
                                f"   Arguments: {tool_args}",
                                None,
                            )

                    # Store assistant message with tool calls
                    assistant_msg = {"role": "assistant", "tool_calls": tool_calls}
                    context_provider.store_message(assistant_msg)
                    messages.append(assistant_msg)

                    # Execute each tool
                    for tool_call in tool_calls:
                        tool_name = tool_call["function"]["name"]
                        logger.debug(f"Executing tool: {tool_name}")

                        # Log tool use to narrative
                        if self.agent_context.get("narrative_logger"):
                            self.agent_context["narrative_logger"].log_tool_use(
                                self.agent_context.get("agent_id", "unknown"),
                                tool_name,
                                "",  # Don't pass reasoning - already logged above
                                json.loads(
                                    tool_call["function"].get("arguments", "{}")
                                ),
                                None,
                            )

                        tool_result = await self._execute_tool(tool_call)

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
                                None,
                            )

                        # Store tool result
                        tool_msg = {
                            "role": "tool",
                            "tool_call_id": tool_call.get("id"),
                            "name": tool_name,
                            "content": json.dumps(tool_result),
                        }
                        context_provider.store_message(tool_msg)
                        messages.append(tool_msg)

                    # Force CONTINUE state after tools
                    agent_state = "CONTINUE"

                    # Update context with tool results for next iteration
                    tool_results_summary = []
                    for msg in messages[-len(tool_calls) :]:
                        if msg.get("role") == "tool":
                            tool_results_summary.append(msg.get("content", ""))

                    current_context = f"Tool results: {'; '.join(tool_results_summary)}"

                elif result["type"] == "response":
                    # Got a response
                    content = result["content"]
                    state = result.get("state", "WAIT_FOR_MAIL")

                    logger.debug(f"Got response from DSPy, length: {len(content)}")
                    logger.debug(f"State from DSPy: {state}")

                    # Log response generation to narrative
                    if self.agent_context.get("narrative_logger"):
                        self.agent_context["narrative_logger"]._write_line(
                            self.agent_context.get("agent_id", "unknown"),
                            f"📝 DSPy generated response (state: {state})",
                            None,
                        )

                    # Add state marker to response
                    content_with_state = f"{content}\n\n~~__ AGENT_STATE: {state} __~~"

                    # Store assistant response
                    assistant_msg = {"role": "assistant", "content": content_with_state}
                    context_provider.store_message(assistant_msg)
                    messages.append(assistant_msg)

                    # Log to narrative (content already logged by DSPy response generation)
                    if self.agent_context.get("narrative_logger"):
                        # Only log the state choice, not the content again
                        self.agent_context["narrative_logger"]._write_line(
                            self.agent_context.get("agent_id", "unknown"),
                            f"\n🏷️ Agent chose state: {state}",
                            None,
                        )

                    final_response = (
                        content_with_state  # Return full response with state
                    )
                    agent_state = state

                elif result["type"] == "continue":
                    # Need more processing
                    logger.debug("DSPy requests continuation")
                    agent_state = "CONTINUE"

                    # Log continuation to narrative
                    if self.agent_context.get("narrative_logger"):
                        self.agent_context["narrative_logger"]._write_line(
                            self.agent_context.get("agent_id", "unknown"),
                            "🔄 DSPy requests continuation (needs more information)",
                            None,
                        )

                    # Add a system message to provide guidance
                    system_msg = {
                        "role": "system",
                        "content": f"Continue processing. Reasoning: {result.get('reasoning', '')}",
                    }
                    messages.append(system_msg)

                # Handle streaming if provided
                if on_stream_chunk and final_response:
                    # Simulate streaming for compatibility
                    chunk_size = 50
                    for i in range(0, len(final_response), chunk_size):
                        on_stream_chunk(final_response[i : i + chunk_size])

            except Exception as e:
                logger.error(f"DSPy iteration failed: {e}")
                # Fall back to error response
                error_msg = f"I encountered an error during processing: {str(e)}"

                assistant_msg = {
                    "role": "assistant",
                    "content": f"{error_msg}\n\n~~__ AGENT_STATE: WAIT_FOR_MAIL __~~",
                }
                context_provider.store_message(assistant_msg)

                return {
                    "response": error_msg,
                    "agent_state": "WAIT_FOR_MAIL",
                    "iterations": iteration,
                    "error": str(e),
                }

        # Estimate cost (rough approximation for DSPy)
        estimated_cost = iteration_tokens * 0.000002  # Rough estimate
        self.total_cost += estimated_cost

        logger.debug("\n=== DSPy AI LOOP COMPLETE ===")
        logger.debug(f"Final response: {final_response[:100]}...")
        logger.debug(f"Final state: {agent_state}")
        logger.debug(f"Total iterations: {iteration}")
        logger.debug(f"Estimated tokens: {iteration_tokens}")
        logger.debug(f"Estimated cost: ${estimated_cost:.4f}")

        return {
            "response": final_response,
            "agent_state": agent_state,
            "iterations": iteration,
            "usage": {
                "total_tokens": iteration_tokens,
                "session_total_tokens": self.total_tokens_used,
                "session_total_cost": self.total_cost,
            },
        }

    def _check_module_updates(self) -> None:
        """Check for module updates and reload if necessary."""
        updated = self.module_registry.check_for_updates()
        if updated:
            logger.info(f"DSPy modules updated: {updated}")
            # Recreate the ReAct module with updated components
            self.react_module = self._create_react_module()
            logger.info(f"Reloaded ReAct module for {self.agent_type} with updates")
