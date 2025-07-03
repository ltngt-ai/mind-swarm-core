"""
Mind-Swarm Tools Infrastructure.

This module provides:
- Tool registry for managing available tools
- Tool discovery for automatic tool loading

Note: BaseTool has been removed. Tools are now YAML + execute_async functions.
"""

from .tool_registry import ToolRegistry, get_tool_registry

__all__ = [
    "ToolRegistry",
    "get_tool_registry",
]
