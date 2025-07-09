"""Specialized DSPy AI loop for individual brains in an M-Brain agent.

This extends ComposableDSPyAILoop to accept custom pipelines for specific brain roles.
"""

from collections.abc import Callable
from typing import Any

from mind_swarm.agent.ai_execution.dspy_loop import DSPyPipeline
from mind_swarm.agent.ai_execution.dspy_loop.composable_dspy_ai_loop import (
    ComposableDSPyAILoop,
)
from mind_swarm.agent.mbrain.mlflow_integration import get_mlflow_tracker
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class BrainDSPyAILoop(ComposableDSPyAILoop):
    """DSPy AI loop that accepts a custom pipeline for brain-specific behavior."""

    def __init__(
        self,
        config: Any,
        ai_service: Any,
        agent_context: dict[str, Any],
        pipeline: DSPyPipeline | None = None,
    ):
        """Initialize brain-specific DSPy AI loop.

        Args:
            config: AI execution configuration
            ai_service: AI service instance
            agent_context: Agent context including brain role
            pipeline: Custom pipeline for this brain (optional)
        """
        # Store custom pipeline before parent init
        self._custom_pipeline = pipeline

        # Initialize parent
        super().__init__(config, ai_service, agent_context)

        # Log brain info
        brain_role = agent_context.get("brain_role", "unknown")
        logger.info(
            f"BrainDSPyAILoop initialized for {brain_role} brain "
            f"with {'custom' if pipeline else 'default'} pipeline"
        )

        # Initialize MLflow tracker if available
        self.mlflow_tracker = get_mlflow_tracker()

    def _create_pipeline(self) -> DSPyPipeline:
        """Create or return the pipeline for this brain."""
        if self._custom_pipeline:
            logger.debug(
                f"Using custom pipeline with {len(self._custom_pipeline.modules)} modules"
            )
            return self._custom_pipeline

        # Fall back to parent's pipeline creation
        return super()._create_pipeline()

    async def wake(self) -> None:
        """Wake the brain AI loop."""
        brain_role = self.agent_context.get("brain_role", "unknown")
        logger.debug(f"{brain_role} brain waking up")
        # No specific wake actions needed for DSPy loops
        pass

    async def sleep(self) -> None:
        """Put the brain AI loop to sleep."""
        brain_role = self.agent_context.get("brain_role", "unknown")
        logger.debug(f"{brain_role} brain going to sleep")
        # No specific sleep actions needed for DSPy loops
        pass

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
        """Process a message using the composable DSPy pipeline.

        This overrides the parent to use filtered tools from the agent.
        """
        # Update DSPy LM context before processing to ensure correct brain role
        import dspy

        if hasattr(dspy.settings, "lm") and dspy.settings.lm:
            dspy.settings.lm._agent_context = self.agent_context

        # If no tools provided and we have an agent reference, get filtered tools
        if tools is None and "agent" in self.agent_context:
            agent = self.agent_context["agent"]
            brain_tool_sets = self.agent_context.get("brain_tool_sets")

            # Use brain-specific tool filtering if available
            if brain_tool_sets and hasattr(agent, "_get_brain_tools"):
                tools = agent._get_brain_tools(brain_tool_sets)
                brain_role = self.agent_context.get("brain_role", "unknown")
                if tools:
                    logger.debug(
                        f"{brain_role} brain using {len(tools)} tools filtered by tool_sets: {brain_tool_sets}"
                    )
                else:
                    logger.debug(f"{brain_role} brain using all tools (no filtering)")

            # Fallback to agent-level tool filtering if no brain-specific tools
            if not tools and hasattr(agent, "_get_agent_tools"):
                tools = agent._get_agent_tools()
                brain_role = self.agent_context.get("brain_role", "unknown")
                if tools:
                    logger.debug(
                        f"{brain_role} brain using {len(tools)} filtered tools from agent"
                    )
                else:
                    logger.debug(f"{brain_role} brain using all tools (no filtering)")

        # Start MLflow tracking if available
        agent_id = self.agent_context.get("agent_id", "unknown")
        brain_role = self.agent_context.get("brain_role", "unknown")

        if self.mlflow_tracker:
            # Track brain execution with MLflow
            with self.mlflow_tracker.track_brain_execution(
                agent_id=agent_id,
                brain_role=brain_role,
                request=message,
                metadata={
                    "tools_count": len(tools) if tools else 0,
                    "pipeline_modules": len(self.pipeline.modules)
                    if hasattr(self, "pipeline")
                    else 0,
                },
            ) as run:
                # Process with parent implementation
                result = await super().process_with_context(
                    message=message,
                    context_provider=context_provider,
                    on_stream_chunk=on_stream_chunk,
                    tools=tools,
                    store_messages=store_messages,
                    response_format=response_format,
                    **kwargs,
                )

                # Log metrics if we have a run
                if run and self.mlflow_tracker:
                    # Log execution metrics
                    self.mlflow_tracker.log_pipeline_metrics(
                        {
                            "response_length": len(result.get("content", "")),
                            "tool_calls_made": len(result.get("tool_calls", [])),
                            "finish_reason": result.get("finish_reason", "unknown"),
                        }
                    )

                    # Log artifacts if significant content
                    if (
                        brain_role == "knowledge"
                        and "plan" in result.get("content", "").lower()
                    ):
                        self.mlflow_tracker.log_brain_artifacts(
                            agent_id=agent_id,
                            brain_role=brain_role,
                            artifacts={"action_plan": result.get("content", "")},
                        )

                return result
        else:
            # No MLflow tracking - just process normally
            return await super().process_with_context(
                message=message,
                context_provider=context_provider,
                on_stream_chunk=on_stream_chunk,
                tools=tools,
                store_messages=store_messages,
                response_format=response_format,
                **kwargs,
            )
