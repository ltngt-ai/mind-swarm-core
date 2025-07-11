"""
M-brain specific pipeline for executing DSPy modules.

This is completely separate from the AI loop infrastructure
and is designed specifically for M-brain agents.
"""

from typing import Any

import dspy

from mind_swarm.agent.mbrain.mbrain_state import MBrainState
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
                try:
                    logger.debug(f"Executing module: {module.__class__.__name__}")

                    result = await module.forward(agent_context=agent_context)

                except Exception as e:
                    logger.error(
                        f"Error executing module {module.__class__.__name__}: {e}",
                        exc_info=True,
                    )
                    raise

            # LLM calls are now logged directly within each DSPy module
            # No need for final cleanup

            # Return final result
            return {
                "response": result,
                "brain": self.brain_name,
                "modules_executed": len(self.modules),
            }
