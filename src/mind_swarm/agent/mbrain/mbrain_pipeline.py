"""
M-brain specific pipeline for executing DSPy modules.

This is completely separate from the AI loop infrastructure
and is designed specifically for M-brain agents.
"""

from typing import Any, cast

import dspy

from mind_swarm.agent.mbrain.mbrain_state import MBrainState
from mind_swarm.agent.mbrain.types import SharedStaticMemory
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class MBrainPipeline:
    """Pipeline for executing M-brain modules."""

    def __init__(
        self,
        brain_name: str,
        lm: dspy.LM,
        modules: list[Any],
        mbrain_state: MBrainState,
        tools: dict[str, Any],
        tool_executor: Any,
        brain_channel: Any | None = None,
        narrative_logger: Any | None = None,
        all_brain_tools: dict[str, dict[str, Any]] | None = None,
        static_memory: dict[str, Any] | None = None,
    ):
        """Initialize M-brain pipeline.

        Args:
            brain_name: Name of the brain
            lm: DSPy language model
            modules: List of brain modules to load
            mbrain_state: Shared M-brain state
            tools: Available tools for this brain
            tool_executor: Tool executor instance
        """
        self.brain_name = brain_name
        self.lm = lm
        self.mbrain_state = mbrain_state
        self.tools = tools
        self.tool_executor = tool_executor
        self.brain_channel = brain_channel
        self.narrative_logger = narrative_logger
        self.all_brain_tools = all_brain_tools or {}
        self.static_memory = static_memory or {}

        # Load and initialize modules
        self.modules = []
        for module_class in modules:
            if isinstance(module_class, type):
                # It's a class, instantiate it
                module = module_class()
            else:
                # It's already an instance
                module = module_class

            # Set shared working memory if the module has it
            if (
                hasattr(module, "working_memory")
                and self.mbrain_state.shared_working_memory is not None
            ):
                module.working_memory = self.mbrain_state.shared_working_memory  # type: ignore[unreachable]
                logger.info(
                    f"🔗 {self.brain_name} brain module {module.__class__.__name__} connected to shared working memory"
                )

            self.modules.append(module)

        logger.info(
            f"Created M-brain pipeline for '{brain_name}' with {len(self.modules)} modules"
        )

    async def execute(self) -> dict[str, Any]:
        """Execute the pipeline.

        Returns:
            Dict with execution results
        """
        # Set the LM context
        with dspy.context(lm=self.lm):
            # Store original shared static memory to restore later
            original_shared_memory = None
            if self.mbrain_state:
                original_shared_memory = (
                    self.mbrain_state.get_shared_static_memory().copy()
                )

                # Merge brain-specific static memory with shared static memory
                # This ensures brains see both their specific knowledge and shared knowledge
                merged_static_memory: dict[str, Any] = dict(original_shared_memory)

                # Add brain-specific static memory (including expanded knowledge packs)
                if self.static_memory:
                    # Brain-specific knowledge should be added to shared_knowledge
                    if "expanded_knowledge" in self.static_memory:
                        current_shared_knowledge = merged_static_memory.get(
                            "shared_knowledge", ""
                        )
                        if current_shared_knowledge:
                            merged_static_memory["shared_knowledge"] = (
                                current_shared_knowledge
                                + "\n\n"
                                + self.static_memory["expanded_knowledge"]
                            )
                        else:
                            merged_static_memory[
                                "shared_knowledge"
                            ] = self.static_memory["expanded_knowledge"]

                    # Add other brain-specific static memory items
                    for key, value in self.static_memory.items():
                        if (
                            key != "expanded_knowledge"
                            and key not in merged_static_memory
                        ):
                            merged_static_memory[key] = value

                # Temporarily update the shared state with merged memory for this brain's execution
                self.mbrain_state.set_shared_static_memory(
                    cast(SharedStaticMemory, merged_static_memory)
                )

            # Create agent context for M-brain
            agent_context = {
                "brain_name": self.brain_name,
                "mbrain_state": self.mbrain_state,
                "tools": self.tools,
                "available_tools": self.tools,  # Brain modules expect this key
                "tool_executor": self.tool_executor,
                "brain_channel": self.brain_channel,
                "narrative_logger": self.narrative_logger,
                "all_brain_tools": self.all_brain_tools,  # All tools by brain for knowledge brain
                "static_memory": self.static_memory,  # Static memory from config
            }

            # Execute modules in sequence
            result = None
            for module in self.modules:
                module_name = module.__class__.__name__
                try:
                    logger.debug(f"Executing module: {module_name}")

                    # Push module onto stack for hierarchical tracking
                    if hasattr(self.narrative_logger, "push_module"):
                        # Extract inputs from context and state
                        inputs = {
                            "mail_body": getattr(self.mbrain_state, "mail_body", ""),
                            "mail_subject": getattr(
                                self.mbrain_state, "mail_subject", ""
                            ),
                            "context_summary": str(
                                agent_context.get("static_memory", {})
                            )[:200]
                            + "...",
                            "available_tools": list(self.tools.keys()),
                        }
                        if self.narrative_logger:
                            self.narrative_logger.push_module(
                                self.brain_name, module_name, inputs
                            )

                    # Log memory before if hierarchical logger
                    if hasattr(self.narrative_logger, "log_memory_before"):
                        # Get memory safely
                        try:
                            hierarchical_memory = (
                                self.mbrain_state.get_hierarchical_memory()
                            )
                            total_tokens = (
                                getattr(hierarchical_memory, "total_tokens", 0)
                                if hierarchical_memory
                                else 0
                            )
                        except Exception:
                            total_tokens = 0

                        memory_data: dict[str, Any] = {
                            "total_tokens": total_tokens,
                            "entries": [],  # Would need actual memory entries
                        }
                        self.narrative_logger.log_memory_before(
                            self.brain_name, "working", memory_data
                        )

                    # Execute module - let runtime handle LLM logging
                    result = await module.forward(agent_context=agent_context)

                    # Pop module from stack
                    if hasattr(self.narrative_logger, "pop_module"):
                        outputs = {
                            "response": str(result.get("response", ""))[:500] + "..."
                            if len(str(result.get("response", ""))) > 500
                            else str(result.get("response", "")),
                            "decision": result.get("decision", "continue"),
                            "status": "success",
                        }
                        if self.narrative_logger:
                            self.narrative_logger.pop_module(outputs, success=True)

                    # Log memory after if hierarchical logger
                    if hasattr(self.narrative_logger, "log_memory_after"):
                        # Get memory safely
                        try:
                            hierarchical_memory = (
                                self.mbrain_state.get_hierarchical_memory()
                            )
                            total_tokens = (
                                getattr(hierarchical_memory, "total_tokens", 0)
                                if hierarchical_memory
                                else 0
                            )
                        except Exception:
                            total_tokens = 0

                        memory_data_after: dict[str, Any] = {
                            "total_tokens": total_tokens,
                            "entries": [],  # Would need actual memory entries
                        }
                        self.narrative_logger.log_memory_after(
                            self.brain_name, "working", memory_data_after
                        )

                except Exception as e:
                    logger.error(
                        f"Error executing module {module_name}: {e}",
                        exc_info=True,
                    )

                    # Pop module on failure
                    if self.narrative_logger and hasattr(
                        self.narrative_logger, "pop_module"
                    ):
                        outputs = {"error": str(e), "status": "failed"}
                        self.narrative_logger.pop_module(outputs, success=False)

                    # Restore original shared memory before raising
                    if self.mbrain_state and original_shared_memory is not None:
                        self.mbrain_state.set_shared_static_memory(
                            original_shared_memory
                        )
                    raise

            # LLM calls are now logged directly within each DSPy module
            # No need for final cleanup

            # Restore original shared memory after successful execution
            if self.mbrain_state and original_shared_memory is not None:
                self.mbrain_state.set_shared_static_memory(original_shared_memory)

            # Return final result
            return {
                "response": result,
                "brain": self.brain_name,
                "modules_executed": len(self.modules),
            }
