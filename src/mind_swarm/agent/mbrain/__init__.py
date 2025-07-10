"""M-Brain implementation for multi-brain agents.

This package provides a clean implementation of M-Brain agents,
separate from traditional agents, with natural DSPy pipeline execution.
"""

from .mbrain_registry import MBrainRegistry, get_mbrain_registry
from .mbrain_state import MBrainState

__all__ = [
    "MBrainRegistry",
    "get_mbrain_registry",
    "MBrainState",
]
