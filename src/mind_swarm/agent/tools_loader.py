"""
Simplified tools loading for M-brain architecture.

M-brains use tools from mbrain_modules/tools, not the legacy tool system.
This module is kept for compatibility but most functionality is removed.
"""

from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


def load_runtime_tools(
    config: dict[str, Any],
    tool_registry: Any,
) -> Any:
    """Legacy function kept for compatibility.

    M-brains load tools directly from mbrain_modules/tools.

    Args:
        config: Configuration dictionary
        tool_registry: Tool registry instance

    Returns:
        None - M-brains don't use the legacy tool system
    """
    logger.info("Legacy tool loading called - M-brains use mbrain_modules/tools")
    return None
