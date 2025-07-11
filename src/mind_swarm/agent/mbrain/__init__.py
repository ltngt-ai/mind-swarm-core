"""M-Brain implementation for multi-brain agents.

This package provides a clean implementation of M-Brain agents,
separate from traditional agents, with natural DSPy pipeline execution.
"""

from .brain_channel import BrainChannel
from .constants import DEFAULT_CONTEXT_LENGTH
from .mbrain_executor import MBrainExecutor
from .mbrain_journal import MBrainJournal
from .mbrain_registry import MBrainConfig, MBrainRegistry, get_mbrain_registry
from .mbrain_state import MBrainState
from .tool_executor import ToolExecutor, create_tool_executor
from .types import BrainMessage

__all__ = [
    "BrainChannel",
    "BrainMessage",
    "DEFAULT_CONTEXT_LENGTH",
    "MBrainExecutor",
    "MBrainJournal",
    "MBrainConfig",
    "MBrainRegistry",
    "get_mbrain_registry",
    "MBrainState",
    "ToolExecutor",
    "create_tool_executor",
]
