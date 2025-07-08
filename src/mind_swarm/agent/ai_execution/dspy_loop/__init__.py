"""DSPy-based AI loop implementation for Mind-Swarm agents."""

from .base_modules import (
    AgentResponseEnhancerModule,
    AgentStateTransitionModule,
    AgentTaskCompletionModule,
    ComposableReActModule,
    DefaultStateTransitionModule,
    DefaultTaskCompletionModule,
)
from .dspy_ai_loop import DSPyAILoop
from .module_registry import (
    DSPyModuleInfo,
    DSPyModuleRegistry,
    get_dspy_module_registry,
)
from .signatures import (
    AgentReasoningSignature,
    StateTransitionSignature,
    ToolSelectionSignature,
)

__all__ = [
    "DSPyAILoop",
    "DSPyModuleRegistry",
    "get_dspy_module_registry",
    "DSPyModuleInfo",
    "AgentTaskCompletionModule",
    "AgentStateTransitionModule",
    "AgentResponseEnhancerModule",
    "ComposableReActModule",
    "DefaultTaskCompletionModule",
    "DefaultStateTransitionModule",
    "AgentReasoningSignature",
    "ToolSelectionSignature",
    "StateTransitionSignature",
]
