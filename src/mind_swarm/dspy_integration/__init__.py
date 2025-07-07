"""DSPy Integration for Mind-Swarm.

This module provides integration with the DSPy framework for optimizing
Mind-Swarm's AI agents and their interactions.
"""

from .adapters.openrouter import OpenRouterAdapter
from .core.base import DSPyModule, DSPySignature
from .modules.agent import OptimizedAgent
from .optimizers.agent_optimizer import AgentOptimizer

__all__ = [
    "DSPyModule",
    "DSPySignature",
    "OpenRouterAdapter",
    "OptimizedAgent",
    "AgentOptimizer",
]
