"""Standard modules for the composable DSPy pipeline.

This package contains the standard modules that implement
core functionality like reasoning, tool selection, and
response generation.
"""

from .reasoning import CoreReasoningModule
from .response_generation import StandardResponseGenerator
from .tool_selection import HintAwareToolSelector, StandardToolSelector

__all__ = [
    "CoreReasoningModule",
    "StandardToolSelector",
    "HintAwareToolSelector",
    "StandardResponseGenerator",
    "get_standard_modules",
]


def get_standard_modules() -> dict[str, type]:
    """Get registry of standard modules.

    Returns:
        Dictionary mapping module IDs to module classes
    """
    return {
        "reasoning": CoreReasoningModule,
        "tool_selection": StandardToolSelector,
        "hint_aware_tool_selection": HintAwareToolSelector,
        "response_generation": StandardResponseGenerator,
    }
