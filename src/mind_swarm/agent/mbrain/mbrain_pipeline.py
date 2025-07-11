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

    async def execute(self, mail_content: str) -> dict[str, Any]:
        """Execute the pipeline with mail content.

        Args:
            mail_content: JSON formatted mail batch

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
                "mail_content": mail_content,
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

                    # Call the module with M-brain style arguments
                    if hasattr(module, "forward"):
                        # DSPy module pattern for M-brain
                        # Modules now expect (mail_content, agent_context)
                        result = await module.forward(
                            mail_content=mail_content, agent_context=agent_context
                        )
                    elif callable(module):
                        # Simple callable
                        result = await module(mail_content, agent_context)
                    else:
                        logger.warning(f"Module {module} is not callable")

                except Exception as e:
                    logger.error(
                        f"Error executing module {module.__class__.__name__}: {e}",
                        exc_info=True,
                    )
                    raise

            # Log LLM calls from history after execution
            if self.narrative_logger and hasattr(self.lm, "history"):
                # Get the current history length
                history_length = len(self.lm.history)

                # Check if we've already logged up to a certain point
                if not hasattr(self, "_last_logged_history_index"):
                    self._last_logged_history_index = 0

                # Log new history entries since last check
                for i in range(self._last_logged_history_index, history_length):
                    try:
                        history_entry = self.lm.history[i]

                        # Extract information from history entry
                        prompt = ""
                        response = ""
                        tokens_used = {}

                        if isinstance(history_entry, dict):
                            # DSPy uses either 'messages' (for chat) or 'prompt' (for text completion)
                            messages = history_entry.get("messages", [])
                            if messages:
                                # Chat-based model - format messages nicely
                                prompt_parts = []
                                for msg in messages:
                                    if isinstance(msg, dict):
                                        role = msg.get("role", "unknown")
                                        content = msg.get("content", "")
                                        prompt_parts.append(f"[{role}]: {content}")
                                prompt = "\n".join(prompt_parts)
                            else:
                                # Text completion model
                                prompt = str(history_entry.get("prompt", ""))

                            # Extract outputs
                            outputs = history_entry.get("outputs", [])
                            if outputs and isinstance(outputs, list):
                                response = outputs[0] if outputs else ""
                            elif isinstance(outputs, str):
                                response = outputs

                            # Extract usage if available
                            usage = history_entry.get("usage", {})
                            if usage:
                                tokens_used = {
                                    "input": usage.get("prompt_tokens", 0),
                                    "output": usage.get("completion_tokens", 0),
                                    "total": usage.get("total_tokens", 0),
                                }
                        else:
                            # Fallback: just convert to string
                            prompt = str(history_entry)

                        # Log the call
                        if prompt or response:
                            # Get model name from history entry or LM
                            model_name = None
                            if isinstance(history_entry, dict):
                                model_name = history_entry.get(
                                    "model"
                                ) or history_entry.get("response_model")
                            if not model_name and hasattr(self.lm, "model"):
                                model_name = str(self.lm.model)

                            self.narrative_logger.log_llm_call(
                                prompt=prompt,
                                response=response,
                                model=model_name,
                                tokens_used=tokens_used if tokens_used else None,
                            )
                    except Exception as e:
                        logger.debug(f"Failed to log LLM history entry: {e}")

                # Update the last logged index
                self._last_logged_history_index = history_length

            # Return final result
            return {
                "response": result,
                "brain": self.brain_name,
                "modules_executed": len(self.modules),
            }
