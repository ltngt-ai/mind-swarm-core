"""Core configuration management for Mind-Swarm.

This module provides system-wide configuration capabilities including
override management and base configuration types.
"""

from .overrides import (
    ConfigOverrideManager,
    OverrideConfig,
    OverrideScope,
    get_override_manager,
    set_agent_override,
    set_global_override,
    set_project_override,
    temporary_override,
)

__all__ = [
    "ConfigOverrideManager",
    "OverrideConfig",
    "OverrideScope",
    "get_override_manager",
    "set_global_override",
    "set_project_override",
    "set_agent_override",
    "temporary_override",
]
