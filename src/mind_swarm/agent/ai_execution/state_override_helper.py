"""Helper for handling tool state overrides.

This module provides shared functionality for processing state overrides
from tool results, avoiding duplication across AI loop components.
"""

from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


def apply_tool_state_overrides(
    tool_results: list[Any],
    response_data: dict[str, Any],
    result: dict[str, Any] | None = None,
) -> None:
    """Check tool results for state overrides and apply them.
    
    Tools can request state overrides (e.g., check_mail setting WAIT_FOR_MAIL
    when no messages are available). This function checks for such overrides
    and applies them to the response data and result.
    
    Args:
        tool_results: List of tool execution results
        response_data: Response data dict to update with override
        result: Optional result dict to also update with override
    """
    for tool_result in tool_results:
        if isinstance(tool_result, dict) and "output" in tool_result:
            output = tool_result["output"]
            if isinstance(output, dict) and "override_agent_state" in output:
                override_state = output["override_agent_state"]
                logger.info(f"Tool requested state override to: {override_state}")
                
                # Update response_data
                response_data["agent_state"] = override_state
                
                # Update result if provided
                if result is not None:
                    result["agent_state"] = override_state
                
                # Only apply the first override found
                break