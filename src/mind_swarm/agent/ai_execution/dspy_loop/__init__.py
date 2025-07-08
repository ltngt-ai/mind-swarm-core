"""Composable DSPy-based AI loop implementation for Mind-Swarm agents."""

from .composable_dspy_ai_loop import ComposableDSPyAILoop
from .composable_module import ChainedModule, ComposableModule, ConditionalModule
from .composable_pipeline import DSPyPipeline
from .module_registry import (
    DSPyModuleInfo,
    DSPyModuleRegistry,
    get_dspy_module_registry,
)
from .pipeline_state import Message, ModuleType, PipelineState, Tool, ToolCall

# Re-export ComposableDSPyAILoop as DSPyAILoop for compatibility
DSPyAILoop = ComposableDSPyAILoop

__all__ = [
    "DSPyAILoop",
    "ComposableDSPyAILoop",
    "DSPyPipeline",
    "ComposableModule",
    "ChainedModule",
    "ConditionalModule",
    "PipelineState",
    "ModuleType",
    "Message",
    "Tool",
    "ToolCall",
    "DSPyModuleRegistry",
    "get_dspy_module_registry",
    "DSPyModuleInfo",
]
