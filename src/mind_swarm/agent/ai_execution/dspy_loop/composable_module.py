"""Base class for composable DSPy modules.

This module defines the base class that all composable modules
must inherit from, along with utilities for module management.
"""

import time
from abc import abstractmethod
from collections.abc import Callable
from typing import Any

import dspy

from mind_swarm.core.logging import get_logger

from .pipeline_state import ModuleType, PipelineState

logger = get_logger(__name__)


class ComposableModule(dspy.Module):
    """Base class for composable DSPy modules.

    All modules in the pipeline must inherit from this class and
    implement the process method. Modules can optionally implement
    should_run to conditionally execute.
    """

    # Module metadata - subclasses should override these
    module_type: ModuleType = ModuleType.TRANSFORMER
    module_id: str = "base_module"
    module_description: str = "Base composable module"
    agent_types: list[str] = []  # Empty = all agents
    priority: int = 0  # Higher priority runs first within a stage

    def __init__(self) -> None:
        super().__init__()
        self.execution_count = 0
        self.total_execution_time = 0.0

    @abstractmethod
    def process(self, state: PipelineState) -> PipelineState:
        """Process the pipeline state.

        This is the main method that modules must implement.
        It should read from the state, perform its processing,
        and update the state with results.

        Args:
            state: The current pipeline state

        Returns:
            The updated pipeline state
        """
        raise NotImplementedError("Subclasses must implement process()")

    def should_run(self, state: PipelineState) -> bool:
        """Determine if this module should run given the current state.

        Override this method to add conditional execution logic.

        Args:
            state: The current pipeline state

        Returns:
            True if the module should run, False otherwise
        """
        # Check if this module is for specific agent types
        if self.agent_types:
            return state.agent_type in self.agent_types
        return True

    def execute(self, state: PipelineState) -> PipelineState:
        """Execute the module with timing and error handling.

        This method is called by the pipeline and handles:
        - Checking if the module should run
        - Timing the execution
        - Error handling
        - Recording contributions

        Args:
            state: The current pipeline state

        Returns:
            The updated pipeline state
        """
        # Check if we should run
        if not self.should_run(state):
            logger.debug(
                f"Skipping module {self.module_id} - should_run returned False"
            )

            # Log to narrative if available
            if hasattr(state, "agent_context") and state.agent_context.get(
                "narrative_logger"
            ):
                narrative = state.agent_context["narrative_logger"]
                agent_id = state.agent_context.get("agent_id", "unknown")
                brain_role = state.agent_context.get("brain_role")

                skip_msg = f"⏭️ Skipping {self.module_id} ({self.module_type.value}) - should_run=False"

                # Add debug info about why it was skipped
                if self.module_id == "knowledge_tool_selection":
                    knowledge_action_needed = state.extracted_info.get(
                        "knowledge_action_needed", False
                    )
                    has_selected_tools = state.has_selected_tools()
                    skip_msg += f" [knowledge_action_needed={knowledge_action_needed}, has_selected_tools={has_selected_tools}, iteration={state.iteration}]"
                elif self.module_id == "knowledge_response":
                    has_response = state.has_response()
                    info_complete = state.extracted_info.get(
                        "information_complete", "not set"
                    )
                    skip_msg += (
                        f" [has_response={has_response}, info_complete={info_complete}]"
                    )
                elif self.module_id == "context_curation":
                    knowledge_action_needed = state.extracted_info.get(
                        "knowledge_action_needed", False
                    )
                    info_complete = state.extracted_info.get(
                        "information_complete", False
                    )
                    has_response = state.has_response()
                    skip_msg += f" [knowledge_action_needed={knowledge_action_needed}, info_complete={info_complete}, has_response={has_response}]"

                if brain_role and hasattr(narrative, "log_brain_thinking"):
                    from mind_swarm.agent.mbrain.brain_config import BrainRole

                    if isinstance(brain_role, str):
                        brain_role = BrainRole(brain_role)
                    narrative.log_brain_thinking(agent_id, brain_role, skip_msg)
                else:
                    narrative._write_line(agent_id, skip_msg, None)

            return state

        # Time the execution
        start_time = time.time()

        try:
            logger.debug(f"Executing module {self.module_id}")

            # Update DSPy context with current module info
            import dspy

            if (
                hasattr(dspy.settings, "lm")
                and dspy.settings.lm
                and hasattr(dspy.settings.lm, "_agent_context")
            ):
                dspy.settings.lm._agent_context["current_module"] = self.module_id
                dspy.settings.lm._agent_context[
                    "current_module_type"
                ] = self.module_type.value

            # Run the module's processing
            state = self.process(state)

            # Record execution time
            execution_time = time.time() - start_time
            state.module_timings[self.module_id] = execution_time
            self.total_execution_time += execution_time
            self.execution_count += 1

            logger.debug(f"Module {self.module_id} completed in {execution_time:.3f}s")

        except Exception as e:
            logger.error(f"Error in module {self.module_id}: {e}", exc_info=True)
            state.error_messages.append(f"{self.module_id}: {str(e)}")

            # Decide whether to stop the pipeline on error
            if self.is_critical():
                state.should_stop = True
                state.stop_reason = f"Critical error in {self.module_id}: {str(e)}"

        return state

    def is_critical(self) -> bool:
        """Determine if errors in this module should stop the pipeline.

        Override this method to mark a module as critical.

        Returns:
            True if the module is critical, False otherwise
        """
        return False

    def get_metrics(self) -> dict[str, Any]:
        """Get execution metrics for this module."""
        avg_time = (
            self.total_execution_time / self.execution_count
            if self.execution_count > 0
            else 0
        )
        return {
            "module_id": self.module_id,
            "module_type": self.module_type.value,
            "execution_count": self.execution_count,
            "total_time": self.total_execution_time,
            "average_time": avg_time,
        }

    def reset_metrics(self) -> None:
        """Reset execution metrics."""
        self.execution_count = 0
        self.total_execution_time = 0.0


class ChainedModule(ComposableModule):
    """A module that chains multiple sub-modules together.

    This is useful for creating module groups that should
    execute together.
    """

    module_type = ModuleType.TRANSFORMER
    module_id = "chained_module"
    module_description = "Chains multiple modules together"

    def __init__(self, modules: list[ComposableModule], module_id: str | None = None):
        super().__init__()
        self.modules = modules
        if module_id:
            self.module_id = module_id

    def process(self, state: PipelineState) -> PipelineState:
        """Process state through all chained modules."""
        for module in self.modules:
            state = module.execute(state)
            if state.should_stop:
                break
        return state

    def should_run(self, state: PipelineState) -> bool:
        """Run if any sub-module should run."""
        return any(module.should_run(state) for module in self.modules)


class ConditionalModule(ComposableModule):
    """A module that conditionally executes another module.

    This wrapper allows adding complex conditions to any module.
    """

    def __init__(
        self, module: ComposableModule, condition_fn: Callable[[PipelineState], bool]
    ) -> None:
        super().__init__()
        self.module = module
        self.condition_fn = condition_fn
        self.module_id = f"conditional_{module.module_id}"
        self.module_type = module.module_type

    def process(self, state: PipelineState) -> PipelineState:
        """Process using the wrapped module."""
        return self.module.process(state)

    def should_run(self, state: PipelineState) -> bool:
        """Check both the condition and the wrapped module's should_run."""
        return self.condition_fn(state) and self.module.should_run(state)
