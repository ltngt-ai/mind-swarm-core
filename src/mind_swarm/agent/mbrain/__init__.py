"""M-Brain implementation for multi-brain agents.

This package provides a clean implementation of M-Brain agents,
separate from traditional agents, with natural DSPy pipeline execution
and comprehensive lifecycle management.
"""

from .brain_channel import BrainChannel
from .constants import DEFAULT_CONTEXT_LENGTH
from .mbrain_executor import MBrainExecutor
from .mbrain_journal import MBrainJournal
from .mbrain_lifecycle import (
    MBrainLifecycleContext,
    MBrainLifecycleEvent,
    MBrainLifecycleManager,
    MBrainLifecycleMetrics,
    MBrainLifecycleState,
    create_mbrain_agent,
    destroy_mbrain_agent,
    get_lifecycle_manager,
    pause_mbrain_agent,
    resume_mbrain_agent,
    sleep_mbrain_agent,
    wake_mbrain_agent,
)
from .mbrain_lifecycle_utils import (
    MBrainLifecycleError,
    cleanup_destroyed_agents,
    create_and_setup_mbrain,
    get_mbrain_status,
    get_mbrain_system_summary,
    list_mbrain_agents_by_state,
    pause_mbrain_for_resource_management,
    resume_mbrain_with_executor,
    sleep_mbrain_gracefully,
    wake_and_execute_mbrain,
)
from .mbrain_registry import MBrainConfig, MBrainRegistry, get_mbrain_registry
from .mbrain_state import MBrainState
from .mbrain_state_persistence import MBrainStatePersistence, SerializedMBrainState
from .tool_executor import ToolExecutor, create_tool_executor
from .types import BrainMessage

__all__ = [
    # Core components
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
    # State persistence
    "MBrainStatePersistence",
    "SerializedMBrainState",
    # Lifecycle management
    "MBrainLifecycleContext",
    "MBrainLifecycleEvent",
    "MBrainLifecycleManager",
    "MBrainLifecycleMetrics",
    "MBrainLifecycleState",
    "get_lifecycle_manager",
    # Lifecycle operations
    "create_mbrain_agent",
    "wake_mbrain_agent",
    "sleep_mbrain_agent",
    "pause_mbrain_agent",
    "resume_mbrain_agent",
    "destroy_mbrain_agent",
    # Lifecycle utilities
    "MBrainLifecycleError",
    "create_and_setup_mbrain",
    "wake_and_execute_mbrain",
    "sleep_mbrain_gracefully",
    "pause_mbrain_for_resource_management",
    "resume_mbrain_with_executor",
    "get_mbrain_status",
    "list_mbrain_agents_by_state",
    "get_mbrain_system_summary",
    "cleanup_destroyed_agents",
]
