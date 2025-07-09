"""Composable DSPy pipeline for agent processing.

This module implements the pipeline that executes composable modules
in sequence, managing state flow and execution control.
"""

import time
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from mind_swarm.core.logging import get_logger

from .composable_module import ComposableModule
from .pipeline_state import Message, ModuleType, PipelineState, Tool

logger = get_logger(__name__)


class DSPyPipeline:
    """Composable pipeline for DSPy agent processing.

    The pipeline executes modules in sequence, passing a shared
    PipelineState object through each module. Modules can be
    organized by type for better structure.
    """

    def __init__(self, modules: list[ComposableModule] | None = None) -> None:
        """Initialize the pipeline.

        Args:
            modules: Initial list of modules (optional)
        """
        self.modules: list[ComposableModule] = modules or []
        self.modules_by_type: dict[ModuleType, list[ComposableModule]] = defaultdict(
            list
        )
        self._organize_modules()

        # Execution hooks
        self.before_module_hooks: list[Callable] = []
        self.after_module_hooks: list[Callable] = []
        self.error_hooks: list[Callable] = []

        # Metrics
        self.execution_count = 0
        self.total_execution_time = 0.0

    def _organize_modules(self) -> None:
        """Organize modules by type for easier management."""
        self.modules_by_type.clear()
        for module in self.modules:
            self.modules_by_type[module.module_type].append(module)

        # Sort modules within each type by priority
        for module_type in self.modules_by_type:
            self.modules_by_type[module_type].sort(
                key=lambda m: m.priority, reverse=True
            )

    def add_module(self, module: ComposableModule) -> "DSPyPipeline":
        """Add a module to the pipeline.

        Args:
            module: The module to add

        Returns:
            Self for chaining
        """
        self.modules.append(module)
        self._organize_modules()
        return self

    def add_modules(self, modules: list[ComposableModule]) -> "DSPyPipeline":
        """Add multiple modules to the pipeline.

        Args:
            modules: List of modules to add

        Returns:
            Self for chaining
        """
        self.modules.extend(modules)
        self._organize_modules()
        return self

    def remove_module(self, module_id: str) -> bool:
        """Remove a module by ID.

        Args:
            module_id: The ID of the module to remove

        Returns:
            True if removed, False if not found
        """
        original_count = len(self.modules)
        self.modules = [m for m in self.modules if m.module_id != module_id]
        self._organize_modules()
        return len(self.modules) < original_count

    def get_modules_by_type(self, module_type: ModuleType) -> list[ComposableModule]:
        """Get all modules of a specific type.

        Args:
            module_type: The type of modules to get

        Returns:
            List of modules of that type
        """
        return self.modules_by_type.get(module_type, [])

    def process(self, initial_state: PipelineState) -> PipelineState:
        """Process the pipeline with the given initial state.

        Args:
            initial_state: The initial pipeline state

        Returns:
            The final pipeline state after all modules
        """
        start_time = time.time()
        state = initial_state

        logger.info(f"Starting pipeline execution with {len(self.modules)} modules")

        # Execute modules in sequence
        for module in self.modules:
            if state.should_stop:
                logger.warning(f"Pipeline stopped early: {state.stop_reason}")
                break

            # Run before hooks
            for hook in self.before_module_hooks:
                try:
                    hook(module, state)
                except Exception as e:
                    logger.error(f"Error in before_module hook: {e}")

            # Execute the module
            try:
                # Store current module in agent context for logging
                if "agent_context" in state.__dict__:
                    state.agent_context["current_module"] = module.module_id
                    state.agent_context[
                        "current_module_type"
                    ] = module.module_type.value

                state = module.execute(state)
            except Exception as e:
                logger.error(f"Unhandled error in module {module.module_id}: {e}")
                # Run error hooks
                for hook in self.error_hooks:
                    try:
                        hook(module, state, e)
                    except Exception as hook_error:
                        logger.error(f"Error in error hook: {hook_error}")

                # Stop on unhandled errors
                state.should_stop = True
                state.stop_reason = f"Unhandled error in {module.module_id}: {str(e)}"
                break

            # Run after hooks
            for hook in self.after_module_hooks:
                try:
                    hook(module, state)
                except Exception as e:
                    logger.error(f"Error in after_module hook: {e}")

        # Record execution time
        execution_time = time.time() - start_time
        self.total_execution_time += execution_time
        self.execution_count += 1

        logger.info(f"Pipeline execution completed in {execution_time:.3f}s")

        # Generate final result if not already set
        if not state.has_response() and not state.has_selected_tools():
            logger.warning(
                "Pipeline completed without generating response or selecting tools"
            )

        return state

    def create_initial_state(
        self,
        message: str,
        conversation_history: list[dict[str, Any]],
        available_tools: list[dict[str, Any]],
        agent_context: dict[str, Any],
    ) -> PipelineState:
        """Create an initial pipeline state from raw inputs.

        Args:
            message: The input message
            conversation_history: List of message dictionaries
            available_tools: List of tool dictionaries
            agent_context: Agent context dictionary

        Returns:
            Initialized PipelineState
        """
        # Convert messages
        messages = []
        for msg in conversation_history:
            messages.append(
                Message(
                    role=msg.get("role", "user"),
                    content=msg.get("content", ""),
                    tool_calls=msg.get("tool_calls"),
                    tool_call_id=msg.get("tool_call_id"),
                    name=msg.get("name"),
                )
            )

        # Convert tools
        tools = []
        for tool_dict in available_tools:
            tools.append(Tool.from_dict(tool_dict))

        # Create state
        return PipelineState(
            input_message=message,
            conversation_history=messages,
            available_tools=tools,
            agent_context=agent_context,
            agent_type=agent_context.get("agent_type", "unknown"),
            agent_id=agent_context.get("agent_id", "unknown"),
            agent_role=agent_context.get("agent_role", "You are a helpful assistant"),
        )

    def add_before_module_hook(self, hook: Callable) -> None:
        """Add a hook that runs before each module.

        Hook signature: hook(module: ComposableModule, state: PipelineState) -> None
        """
        self.before_module_hooks.append(hook)

    def add_after_module_hook(self, hook: Callable) -> None:
        """Add a hook that runs after each module.

        Hook signature: hook(module: ComposableModule, state: PipelineState) -> None
        """
        self.after_module_hooks.append(hook)

    def add_error_hook(self, hook: Callable) -> None:
        """Add a hook that runs on module errors.

        Hook signature: hook(module: ComposableModule, state: PipelineState, error: Exception) -> None
        """
        self.error_hooks.append(hook)

    def get_metrics(self) -> dict[str, Any]:
        """Get pipeline execution metrics."""
        module_metrics = [m.get_metrics() for m in self.modules]

        return {
            "pipeline_execution_count": self.execution_count,
            "pipeline_total_time": self.total_execution_time,
            "pipeline_average_time": (
                self.total_execution_time / self.execution_count
                if self.execution_count > 0
                else 0
            ),
            "module_count": len(self.modules),
            "modules_by_type": {
                t.value: len(ms) for t, ms in self.modules_by_type.items()
            },
            "module_metrics": module_metrics,
        }

    def reset_metrics(self) -> None:
        """Reset all metrics."""
        self.execution_count = 0
        self.total_execution_time = 0.0
        for module in self.modules:
            module.reset_metrics()

    def clone(self) -> "DSPyPipeline":
        """Create a copy of this pipeline."""
        # Note: This creates a shallow copy of modules
        # If modules have state, you may need deep copying
        new_pipeline = DSPyPipeline(self.modules[:])
        new_pipeline.before_module_hooks = self.before_module_hooks[:]
        new_pipeline.after_module_hooks = self.after_module_hooks[:]
        new_pipeline.error_hooks = self.error_hooks[:]
        return new_pipeline
