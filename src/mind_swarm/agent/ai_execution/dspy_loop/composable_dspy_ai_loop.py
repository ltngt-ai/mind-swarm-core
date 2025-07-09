"""Composable DSPy AI loop implementation.

This module implements a DSPy AI loop using the composable pipeline
architecture, allowing for modular and extensible agent behavior.
"""

import json
from collections.abc import Callable
from typing import Any

import dspy

from mind_swarm.agent.ai_execution.ai_loop import AILoop
from mind_swarm.core.logging import get_logger

from .composable_module import ComposableModule
from .composable_pipeline import DSPyPipeline
from .dspy_log_formatter import format_dspy_forward, format_dspy_response
from .pipeline_state import PipelineState, ToolCall
from .standard_modules import (
    CoreReasoningModule,
    StandardResponseGenerator,
    StandardToolSelector,
)

logger = get_logger(__name__)


class ComposableDSPyAILoop(AILoop):
    """AI loop implementation using composable DSPy pipeline."""

    def __init__(self, config: Any, ai_service: Any, agent_context: dict[str, Any]):
        """Initialize composable DSPy AI loop."""
        super().__init__(config, ai_service, agent_context)

        # Configure DSPy with the language model
        self._configure_dspy()

        # Extract agent info
        self.agent_role = self._extract_agent_role(agent_context)
        self.agent_type = agent_context.get("agent_type", "unknown")
        logger.info(f"ComposableDSPyAILoop initialized for {self.agent_type} agent")
        logger.debug(
            f"Agent role: {self.agent_role[:200]}..."
            if len(self.agent_role) > 200
            else f"Agent role: {self.agent_role}"
        )

        # Initialize pipeline
        self.pipeline = self._create_pipeline()

        # Add debugging hooks if in debug mode
        if logger.isEnabledFor(10):  # DEBUG level
            self._add_debug_hooks()

    @property
    def uses_traditional_prompts(self) -> bool:
        """Composable DSPy agents don't use traditional system prompts."""
        return False

    def _configure_dspy(self) -> None:
        """Configure DSPy with the appropriate language model."""
        # Get model configuration
        model_id = self.config.model_id
        provider = self.config.provider
        temperature = self.config.temperature
        max_tokens = self.config.max_tokens

        logger.info(f"Configuring DSPy with model: {provider}/{model_id}")

        # DSPy uses LiteLLM under the hood, so we need to format the model string
        # according to LiteLLM's expectations
        if provider == "openrouter":
            # For OpenRouter, we need to prefix with "openrouter/"
            # even though the model_id already has provider/model format
            model_string = f"openrouter/{model_id}"
        elif provider == "openai":
            model_string = f"openai/{model_id}"
        elif provider == "anthropic":
            model_string = f"anthropic/{model_id}"
        else:
            # For other providers, assume they follow the provider/model format
            model_string = f"{provider}/{model_id}"

        # Set up environment variables if needed
        import os

        if self.config.api_key:
            if provider == "openai":
                os.environ["OPENAI_API_KEY"] = self.config.api_key
            elif provider == "anthropic":
                os.environ["ANTHROPIC_API_KEY"] = self.config.api_key
            elif provider == "openrouter":
                os.environ["OPENROUTER_API_KEY"] = self.config.api_key
            else:
                # Generic API key environment variable
                os.environ[f"{provider.upper()}_API_KEY"] = self.config.api_key

        # Create the language model
        lm = dspy.LM(
            model=model_string,
            temperature=temperature,
            max_tokens=max_tokens,
            cache=True,  # Enable caching for better performance
        )

        # Debug: Log what methods are available on the LM
        logger.info(f"DSPy LM object type: {type(lm)}")
        logger.info(
            f"DSPy LM methods: {[method for method in dir(lm) if not method.startswith('_')]}"
        )

        # Store agent context on LM for logging
        lm._agent_context = self.agent_context

        # Try to hook into different possible methods
        methods_to_hook = [
            "__call__",
            "forward",
            "aforward",
            "generate",
            "request",
            "_generate_signature",
        ]

        for method_name in methods_to_hook:
            if hasattr(lm, method_name):
                logger.info(f"Found method {method_name} on DSPy LM, hooking it")
                original_method = getattr(lm, method_name)

                def create_logged_method(orig_method: Any, name: str) -> Any:
                    def logged_method(*args: Any, **kwargs: Any) -> Any:
                        # Log the call
                        logger.info(f"🔥 DSPy LLM {name.upper()} CALL:")
                        logger.info(f"📤 ARGS: {args}")
                        logger.info(f"📤 KWARGS: {kwargs}")

                        # Also log to narrative if available
                        if hasattr(lm, "_agent_context") and lm._agent_context.get(
                            "narrative_logger"
                        ):
                            narrative = lm._agent_context["narrative_logger"]
                            agent_id = lm._agent_context.get("agent_id", "unknown")
                            brain_role = lm._agent_context.get("brain_role")
                            current_module = lm._agent_context.get("current_module", "")
                            module_info = (
                                f" [{current_module}]" if current_module else ""
                            )
                            formatted_log = (
                                f"🔥 DSPy FORWARD{module_info}:\n"
                                + format_dspy_forward(args, kwargs)
                            )

                            # Check if we're in a brain context
                            if brain_role and hasattr(narrative, "log_brain_thinking"):
                                from mind_swarm.agent.mbrain.brain_config import (
                                    BrainRole,
                                )

                                if isinstance(brain_role, str):
                                    brain_role = BrainRole(brain_role)
                                narrative.log_brain_thinking(
                                    agent_id, brain_role, formatted_log.strip()
                                )
                            else:
                                # Write each line separately to maintain formatting
                                for line in formatted_log.split("\n"):
                                    narrative._write_line(agent_id, line, None)

                        # Make the actual call
                        result = orig_method(*args, **kwargs)

                        # Log the response
                        logger.info(f"📥 RESPONSE:\n{result}")
                        logger.info(f"🔥 END DSPy LLM {name.upper()} CALL")

                        # Also log response to narrative
                        if hasattr(lm, "_agent_context") and lm._agent_context.get(
                            "narrative_logger"
                        ):
                            narrative = lm._agent_context["narrative_logger"]
                            agent_id = lm._agent_context.get("agent_id", "unknown")
                            brain_role = lm._agent_context.get("brain_role")
                            current_module = lm._agent_context.get("current_module", "")
                            module_info = (
                                f" [{current_module}]" if current_module else ""
                            )
                            formatted_response = (
                                f"🔥 DSPy RESPONSE{module_info}:\n"
                                + format_dspy_response(result)
                            )

                            # Check if we're in a brain context
                            if brain_role and hasattr(narrative, "log_brain_thinking"):
                                from mind_swarm.agent.mbrain.brain_config import (
                                    BrainRole,
                                )

                                if isinstance(brain_role, str):
                                    brain_role = BrainRole(brain_role)
                                narrative.log_brain_thinking(
                                    agent_id, brain_role, formatted_response.strip()
                                )
                            else:
                                # Write each line separately to maintain formatting
                                for line in formatted_response.split("\n"):
                                    narrative._write_line(agent_id, line, None)

                        return result

                    return logged_method

                # Replace the method
                setattr(
                    lm, method_name, create_logged_method(original_method, method_name)
                )
            else:
                logger.info(f"Method {method_name} not found on DSPy LM")

        # Configure DSPy
        dspy.configure(lm=lm)
        logger.info(
            f"Configured DSPy with {provider} provider and model {model_string} (with LLM logging)"
        )

    def _extract_agent_role(self, agent_context: dict[str, Any]) -> str:
        """Extract agent role from context."""
        # Try system prompt first
        system_prompt = agent_context.get("system_prompt", "")
        if system_prompt:
            # Look for role section
            import re

            role_match = re.search(
                r"## YOUR ROLE.*?\n(.*?)(?=##|\Z)", system_prompt, re.DOTALL
            )
            if role_match:
                return role_match.group(1).strip()

        # Fallback to agent type
        agent_type = agent_context.get("agent_type", "agent")
        return f"You are a {agent_type} agent in the Mind-Swarm system"

    def _create_pipeline(self) -> DSPyPipeline:
        """Create the pipeline for this agent."""
        # Start with standard modules
        modules = [
            CoreReasoningModule(),
            StandardToolSelector(),
            StandardResponseGenerator(),
        ]

        # Load agent-specific composable modules from registry
        from .module_registry import get_dspy_module_registry

        registry = get_dspy_module_registry()

        # Ensure runtime modules are loaded
        from pathlib import Path

        runtime_path = Path.home() / "projects" / "mind-swarm-runtime"
        if runtime_path.exists():
            registry.add_runtime_path(runtime_path)
            registry.load_modules_from_runtime()

        agent_modules = registry.get_modules_for_agent(self.agent_type)

        # Filter for composable modules and instantiate them
        for module_info in agent_modules:
            if module_info.metadata.get("composable"):
                try:
                    module_instance = module_info.get_instance()
                    modules.append(module_instance)
                    logger.info(
                        f"Added composable module '{module_info.module_id}' "
                        f"to {self.agent_type} pipeline"
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to instantiate module '{module_info.module_id}': {e}"
                    )

        # Sort modules by type and priority for optimal execution order
        from .pipeline_state import ModuleType

        type_order = [
            ModuleType.ANALYZER,
            ModuleType.REASONER,
            ModuleType.PLANNER,
            ModuleType.TOOL_SELECTOR,
            ModuleType.EXECUTOR,
            ModuleType.GENERATOR,
            ModuleType.VALIDATOR,
            ModuleType.TRANSFORMER,
        ]

        def module_sort_key(module: ComposableModule) -> tuple[int, int]:
            # Get module type order (default to 99 if not in list)
            type_idx = 99
            if hasattr(module, "module_type") and module.module_type in type_order:
                type_idx = type_order.index(module.module_type)

            # Get priority (higher priority = earlier execution within type)
            priority = getattr(module, "priority", 0)

            return (type_idx, -priority)  # Negative priority for reverse sort

        modules.sort(key=module_sort_key)

        logger.info(
            f"Created pipeline for {self.agent_type} with {len(modules)} modules: "
            f"{[m.module_id for m in modules]}"
        )

        return DSPyPipeline(modules)

    def _add_debug_hooks(self) -> None:
        """Add debugging hooks to the pipeline."""

        def before_module(module: ComposableModule, state: PipelineState) -> None:
            logger.debug(f"\n=== Executing {module.module_id} ===")

        def after_module(module: ComposableModule, state: PipelineState) -> None:
            logger.debug(f"=== Completed {module.module_id} ===")
            if module.module_id in state.module_contributions:
                logger.debug(
                    f"Contribution: {state.module_contributions[module.module_id]}"
                )

        self.pipeline.add_before_module_hook(before_module)
        self.pipeline.add_after_module_hook(after_module)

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
        """Process a message using the composable DSPy pipeline."""

        logger.debug(f"Processing message: {message[:100]}...")

        # Get conversation history
        messages = await context_provider.retrieve_messages()

        # Add user message if needed
        if store_messages and message:
            context_provider.store_message({"role": "user", "content": message})
            messages.append({"role": "user", "content": message})

        # Use provided tools or get all
        if tools is None:
            tools = self.tool_registry.get_all_tool_definitions()

        # Prepare agent context with static memory if available
        enhanced_context = {
            **self.agent_context,
            "current_task": self.agent_context.get(
                "current_task", "Process user request"
            ),
            "agent_role": self.agent_role,
            "system_prompt": self.agent_context.get("system_prompt", ""),
        }

        # Load static memory knowledge packs if configured
        static_memory = self.agent_context.get("static_memory", {})
        logger.debug(f"Static memory config: {static_memory}")

        # Initialize knowledge service
        from mind_swarm.services.knowledge_pack_service import KnowledgePackService

        knowledge_service = KnowledgePackService()

        # Debug: log available packs
        available_packs = knowledge_service.list_pack_ids()
        logger.debug(f"Available knowledge packs: {available_packs}")

        loaded_packs = {}

        # Load manually specified packs
        if static_memory and "knowledge_packs" in static_memory:
            logger.info(
                f"Loading static memory packs: {static_memory['knowledge_packs']}"
            )

            for pack_id in static_memory["knowledge_packs"]:
                try:
                    pack = knowledge_service.get_knowledge_pack(pack_id)
                    if pack:
                        # Convert RuntimeKnowledgePack to dict for easier use
                        pack_dict = {
                            "id": pack.id,
                            "title": pack.name,
                            "description": pack.description,
                            "content": pack.to_prompt_content(),  # Get the formatted content
                            "tags": pack.tags,
                        }
                        loaded_packs[pack_id] = pack_dict
                        logger.debug(f"Loaded static memory pack: {pack_id}")
                except Exception as e:
                    logger.warning(f"Failed to load static memory pack {pack_id}: {e}")

        # Auto-load tool knowledge packs based on tool_sets
        # For brain contexts, tool_sets are stored as "brain_tool_sets"
        # For non-brain agents, tool_sets might be at the agent level
        tool_sets = self.agent_context.get(
            "brain_tool_sets", []
        ) or self.agent_context.get("tool_sets", [])
        if tool_sets:
            logger.info(f"Auto-loading tool knowledge packs for tool_sets: {tool_sets}")

            # Get all registered tools
            all_tools = self.tool_registry.get_all_tools()

            # For each tool, check if it belongs to one of our tool_sets
            for tool_name, tool_dict in all_tools.items():
                tool_set = tool_dict.get("_tool_set", "general")

                # Check if this tool's set is in our allowed tool_sets
                if tool_set in tool_sets:
                    # Check if this tool has a knowledge pack
                    tool_pack_id = tool_dict.get("knowledge_pack")
                    if (
                        tool_pack_id and tool_pack_id not in loaded_packs
                    ):  # Avoid duplicates
                        try:
                            pack = knowledge_service.get_knowledge_pack(tool_pack_id)
                            if pack:
                                pack_dict = {
                                    "id": pack.id,
                                    "title": pack.name,
                                    "description": pack.description,
                                    "content": pack.to_prompt_content(),
                                    "tags": pack.tags,
                                }
                                loaded_packs[tool_pack_id] = pack_dict
                                logger.info(
                                    f"Auto-loaded tool knowledge pack: {tool_pack_id} for tool: {tool_name} in set: {tool_set}"
                                )
                        except Exception as e:
                            logger.debug(
                                f"Tool knowledge pack {tool_pack_id} not found: {e}"
                            )

        # Add loaded packs to context
        if loaded_packs:
            # Format static memory content similar to how prompt_loader does it
            static_memory_parts = []

            # Add headers for different categories
            manual_packs = []
            tool_packs = []

            for pack_id, pack_dict in loaded_packs.items():
                if pack_id.startswith("tool-"):
                    tool_packs.append((pack_id, pack_dict))
                else:
                    manual_packs.append((pack_id, pack_dict))

            # Add manually specified packs first
            if manual_packs:
                static_memory_parts.append(
                    "\n" + "#" * 80 + "\n# STATIC KNOWLEDGE\n" + "#" * 80
                )
                for _, pack_dict in manual_packs:
                    static_memory_parts.append(pack_dict.get("content", ""))

            # Add tool knowledge packs
            if tool_packs:
                static_memory_parts.append(
                    "\n" + "#" * 80 + "\n# TOOL KNOWLEDGE\n" + "#" * 80
                )
                for _, pack_dict in tool_packs:
                    static_memory_parts.append(pack_dict.get("content", ""))

            # Join all parts into a single static memory string
            static_memory_content = "\n".join(static_memory_parts)

            # Store both the formatted content and the pack dictionaries
            enhanced_context["static_memory_content"] = static_memory_content
            enhanced_context["static_knowledge_packs"] = loaded_packs
            logger.info(f"Loaded {len(loaded_packs)} static memory knowledge packs")

            # Log static memory to narrative if available (only once per session)
            narrative_logger = self.agent_context.get("narrative_logger")
            brain_role = self.agent_context.get("brain_role")
            if (
                narrative_logger
                and brain_role
                and hasattr(narrative_logger, "log_static_memory")
            ):
                # Check if we've already logged static memory for this brain
                logged_key = f"_static_memory_logged_{brain_role}"
                if not self.agent_context.get(logged_key, False):
                    from mind_swarm.agent.mbrain.brain_config import BrainRole

                    if isinstance(brain_role, str):
                        brain_role = BrainRole(brain_role)
                    narrative_logger.log_static_memory(
                        self.agent_context.get("agent_id", "unknown"),
                        brain_role,
                        loaded_packs,
                    )
                    # Mark as logged
                    self.agent_context[logged_key] = True

        # Create initial state
        state = self.pipeline.create_initial_state(
            message=message,
            conversation_history=messages,
            available_tools=tools,
            agent_context=enhanced_context,
        )

        # Log to narrative
        if self.agent_context.get("narrative_logger"):
            self._log_pipeline_start(state)

        # Main processing loop
        max_iterations = 10
        iteration = 0

        while iteration < max_iterations:
            iteration += 1
            state.iteration = iteration  # Update state with current iteration
            logger.debug(f"\n--- Pipeline Iteration {iteration} ---")

            # Log iteration start to narrative
            if self.agent_context.get("narrative_logger"):
                narrative = self.agent_context["narrative_logger"]
                agent_id = self.agent_context.get("agent_id", "unknown")
                brain_role = self.agent_context.get("brain_role")

                if brain_role and hasattr(narrative, "log_brain_thinking"):
                    from mind_swarm.agent.mbrain.brain_config import BrainRole

                    if isinstance(brain_role, str):
                        brain_role = BrainRole(brain_role)
                    narrative.log_brain_thinking(
                        agent_id, brain_role, f"🔄 Pipeline Iteration {iteration}"
                    )
                else:
                    narrative.log_agent_monologue(
                        agent_id,
                        f"🔄 Pipeline Iteration {iteration}",
                    )

            # Run the pipeline
            state = self.pipeline.process(state)

            # Log what tools were selected this iteration
            if state.has_selected_tools() and self.agent_context.get(
                "narrative_logger"
            ):
                tool_names = [tc.tool_name for tc in state.selected_tools]
                narrative = self.agent_context["narrative_logger"]
                agent_id = self.agent_context.get("agent_id", "unknown")
                brain_role = self.agent_context.get("brain_role")

                if brain_role and hasattr(narrative, "log_brain_thinking"):
                    from mind_swarm.agent.mbrain.brain_config import BrainRole

                    if isinstance(brain_role, str):
                        brain_role = BrainRole(brain_role)
                    narrative.log_brain_thinking(
                        agent_id,
                        brain_role,
                        f"🔧 Selected tools: {', '.join(tool_names)}",
                    )
                else:
                    narrative.log_agent_monologue(
                        agent_id,
                        f"🔧 Selected tools: {', '.join(tool_names)}",
                    )

            # Check if we should stop
            if state.should_stop:
                logger.warning(f"Pipeline stopped: {state.stop_reason}")
                break

            # Handle tool calls
            if state.has_selected_tools() and not state.has_response():
                # Execute tools
                tool_results = await self._execute_tools(state, context_provider)

                # Add tool results to conversation
                for tool_call, result in tool_results:
                    tool_msg = {
                        "role": "tool",
                        "tool_call_id": f"call_{id(tool_call)}",
                        "name": tool_call.tool_name,
                        "content": json.dumps(result),
                    }
                    if store_messages:
                        context_provider.store_message(tool_msg)
                    messages.append(tool_msg)

                # Clear selected tools for next iteration
                state.selected_tools.clear()

                # Update state for next iteration
                state.input_message = ""  # No new input
                # Convert messages back to Message objects
                from .pipeline_state import Message

                state.conversation_history = [
                    Message(
                        role=msg.get("role") if isinstance(msg, dict) else msg.role,
                        content=(
                            msg.get("content") if isinstance(msg, dict) else msg.content
                        ),
                        tool_calls=(
                            msg.get("tool_calls")
                            if isinstance(msg, dict)
                            else msg.tool_calls
                        ),
                        tool_call_id=(
                            msg.get("tool_call_id")
                            if isinstance(msg, dict)
                            else msg.tool_call_id
                        ),
                        name=msg.get("name") if isinstance(msg, dict) else msg.name,
                    )
                    for msg in messages
                ]

                # IMPORTANT: Preserve pipeline state across iterations
                # The pipeline modules need access to previously extracted information
                # Don't reset extracted_info or reasoning_context completely

                # Only update specific flags for the next iteration
                state.extracted_info["action_needed"] = False  # Reset
                state.extracted_info["response_ready"] = True  # Try to respond now

                continue

            # If we have a response, we're done
            if state.has_response():
                break

            # If no progress was made, stop
            logger.warning("No progress made in pipeline iteration")
            logger.debug(f"State after iteration {iteration}:")
            logger.debug(f"  - has_response: {state.has_response()}")
            logger.debug(f"  - has_selected_tools: {state.has_selected_tools()}")
            logger.debug(f"  - extracted_info: {state.extracted_info}")
            logger.debug(f"  - reasoning_context: {state.reasoning_context}")
            logger.debug(f"  - tool_selection_hints: {state.tool_selection_hints}")
            break

        # Handle case where no response was generated
        if not state.has_response():
            state.set_response(
                "I encountered an issue processing your request. Please try again.",
                "WAIT_FOR_MAIL",
            )

        # Store final response
        if store_messages:
            final_msg = {
                "role": "assistant",
                "content": (state.response or "")
                + f"\n\n~~__ AGENT_STATE: {state.next_state} __~~",
            }
            context_provider.store_message(final_msg)

        # Handle streaming
        if on_stream_chunk and state.response:
            # Simulate streaming
            chunk_size = 50
            for i in range(0, len(state.response), chunk_size):
                on_stream_chunk(state.response[i : i + chunk_size])

        # Log completion
        if self.agent_context.get("narrative_logger"):
            self._log_pipeline_complete(state, iteration)

        # Return result
        return {
            "response": state.response,
            "agent_state": state.next_state,
            "iterations": iteration,
            "reasoning": state.final_reasoning,
            "pipeline_metrics": self.pipeline.get_metrics(),
        }

    async def _execute_tools(
        self, state: PipelineState, context_provider: Any
    ) -> list[tuple[ToolCall, Any]]:
        """Execute selected tools."""
        results = []

        # Store tool calls message
        if state.selected_tools:
            tool_calls_msg = {
                "role": "assistant",
                "tool_calls": [tc.to_openai_format() for tc in state.selected_tools],
            }
            context_provider.store_message(tool_calls_msg)

        # Execute each tool
        for tool_call in state.selected_tools:
            logger.debug(f"Executing tool: {tool_call.tool_name}")

            # Log to narrative with more detail
            if self.agent_context.get("narrative_logger"):
                narrative = self.agent_context["narrative_logger"]
                agent_id = self.agent_context.get("agent_id", "unknown")
                brain_role = self.agent_context.get("brain_role")

                # Log tool use with reasoning
                tool_msg = f"🛠️ {tool_call.reasoning or 'Using ' + tool_call.tool_name}"

                if brain_role and hasattr(narrative, "log_brain_thinking"):
                    from mind_swarm.agent.mbrain.brain_config import BrainRole

                    if isinstance(brain_role, str):
                        brain_role = BrainRole(brain_role)
                    narrative.log_brain_thinking(agent_id, brain_role, tool_msg)
                else:
                    narrative._write_line(agent_id, tool_msg, None)

                # Log the actual tool call
                narrative.log_tool_use(
                    agent_id,
                    tool_call.tool_name,
                    tool_call.reasoning or "",
                    tool_call.arguments,
                    None,
                )

            # Execute tool (reuse parent class method)
            openai_format = tool_call.to_openai_format()
            result = await self._execute_tool(openai_format)

            # Log result
            if self.agent_context.get("narrative_logger"):
                self.agent_context["narrative_logger"].log_tool_result(
                    self.agent_context.get("agent_id", "unknown"),
                    tool_call.tool_name,
                    (
                        result.get("status") == "success"
                        if isinstance(result, dict)
                        else True
                    ),
                    result,
                    None,
                )

            results.append((tool_call, result))

        return results

    def _log_pipeline_start(self, state: PipelineState) -> None:
        """Log pipeline start to narrative."""
        narrative = self.agent_context["narrative_logger"]
        agent_id = self.agent_context.get("agent_id", "unknown")
        brain_role = self.agent_context.get("brain_role")

        # Check if we're in a brain context
        if brain_role and hasattr(narrative, "log_brain_thinking"):
            # Use brain-specific logging
            from mind_swarm.agent.mbrain.brain_config import BrainRole

            # Convert string to BrainRole enum if needed
            if isinstance(brain_role, str):
                brain_role = BrainRole(brain_role)

            narrative.log_brain_thinking(
                agent_id,
                brain_role,
                f"🔄 Starting composable DSPy pipeline with {len(self.pipeline.modules)} modules\n"
                f"🔨 Available tools ({len(state.available_tools)}): {', '.join([t.name for t in state.available_tools])}\n"
                f"📋 Pipeline modules: {', '.join([f'{m.module_id} ({m.module_type.value})' for m in self.pipeline.modules])}",
            )
        else:
            # Use regular logging
            narrative._write_line(
                agent_id,
                f"🔄 Starting composable DSPy pipeline with {len(self.pipeline.modules)} modules",
                None,
            )

            # Log available tools
            tool_names = [t.name for t in state.available_tools]
            narrative._write_line(
                agent_id,
                f"🔨 Available tools ({len(tool_names)}): {', '.join(tool_names)}",
                None,
            )

            # Log pipeline modules
            module_summary = []
            for module in self.pipeline.modules:
                module_summary.append(
                    f"{module.module_id} ({module.module_type.value})"
                )
            narrative._write_line(
                agent_id,
                f"📋 Pipeline modules: {', '.join(module_summary)}",
                None,
            )

    def _log_pipeline_complete(self, state: PipelineState, iterations: int) -> None:
        """Log pipeline completion to narrative."""
        narrative = self.agent_context["narrative_logger"]
        agent_id = self.agent_context.get("agent_id", "unknown")
        brain_role = self.agent_context.get("brain_role")

        # Build completion message
        completion_msg = f"✅ Pipeline complete after {iterations} iteration(s)"
        if state.module_contributions:
            contribution_lines = [
                f"  • {module_id}: {contribution}"
                for module_id, contribution in state.module_contributions.items()
            ]
            completion_msg += "\n" + "\n".join(contribution_lines)

        # Check if we're in a brain context
        if brain_role and hasattr(narrative, "log_brain_thinking"):
            from mind_swarm.agent.mbrain.brain_config import BrainRole

            if isinstance(brain_role, str):
                brain_role = BrainRole(brain_role)
            narrative.log_brain_thinking(agent_id, brain_role, completion_msg)
        else:
            # Use regular logging
            narrative._write_line(
                agent_id, f"✅ Pipeline complete after {iterations} iteration(s)", None
            )
            # Log module contributions
            for module_id, contribution in state.module_contributions.items():
                narrative._write_line(
                    agent_id, f"  • {module_id}: {contribution}", None
                )
