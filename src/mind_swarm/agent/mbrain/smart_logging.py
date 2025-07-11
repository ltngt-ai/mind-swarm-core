"""
Smart logging utilities for M-brain to reduce verbosity.

These are wrapper functions that add intelligence to logging without
requiring changes to the narrative logger interface.
"""

import hashlib
import json
from typing import Any


class SmartLoggingState:
    """Global state for smart logging across M-brain modules."""

    def __init__(self) -> None:
        self.shown_tool_lists: dict[str, str] = {}  # brain_name -> hash
        self.memory_states: dict[
            str, dict[str, int]
        ] = {}  # brain_name -> {tokens, budget}
        self.show_count: dict[str, int] = {}  # key -> count

    def reset(self) -> None:
        """Reset state for new execution."""
        self.shown_tool_lists.clear()
        self.memory_states.clear()
        self.show_count.clear()


# Global instance
_smart_state = SmartLoggingState()


def get_verbosity() -> str:
    """Get current verbosity level from environment."""
    import os

    return os.environ.get("MBRAIN_LOG_LEVEL", "normal").lower()


def hash_content(content: Any) -> str:
    """Create a hash of content for comparison."""
    content_str = (
        json.dumps(content, sort_keys=True)
        if isinstance(content, dict | list)
        else str(content)
    )
    return hashlib.md5(content_str.encode()).hexdigest()[:8]


def log_memory_smart(
    logger: Any, brain_name: str, tokens: int, budget: int, force: bool = False
) -> None:
    """Log memory state with change detection."""
    key = f"{brain_name}_memory"
    current = {"tokens": tokens, "budget": budget}

    # Check if changed
    if key in _smart_state.memory_states and not force:
        last = _smart_state.memory_states[key]
        if last["tokens"] == tokens and get_verbosity() != "verbose":
            # No change, skip or show compact
            logger.log_agent_monologue(f"💭 Memory unchanged: {tokens} tokens")
            return

    # Log with delta if we have history
    if key in _smart_state.memory_states:
        last = _smart_state.memory_states[key]
        delta = tokens - last["tokens"]
        if delta != 0:
            delta_str = f" ({'+' if delta > 0 else ''}{delta})"
            logger.log_agent_monologue(f"💭 Memory curated for {brain_name}:")
            logger.log_agent_monologue(f"   Total tokens: {tokens}{delta_str}")
        else:
            logger.log_agent_monologue(f"💭 Memory: {tokens} tokens (unchanged)")
    else:
        logger.log_agent_monologue(f"💭 Memory curated for {brain_name}:")
        logger.log_agent_monologue(f"   Total tokens: {tokens}")

    logger.log_agent_monologue(f"   Budget remaining: {budget}")
    _smart_state.memory_states[key] = current


def log_tools_smart(
    logger: Any,
    brain_name: str,
    tools: list[str],
    context: str = "",
    always_show: int = 5,
) -> None:
    """Log tool list with intelligent summarization."""
    # Create hash of tool list
    tools_hash = hash_content(sorted(tools))
    key = f"{brain_name}_tools"

    # Check if we've shown this exact list before
    if key in _smart_state.shown_tool_lists:
        if _smart_state.shown_tool_lists[key] == tools_hash:
            count = _smart_state.show_count.get(key, 0)
            if count >= 2 and get_verbosity() != "verbose":
                # Already shown twice, just summarize
                logger.log_agent_monologue(
                    f"   ℹ️ Using standard tool set ({len(tools)} tools)"
                )
                return

    # Show the list but maybe truncated
    logger.log_agent_monologue(f"   Available tools ({len(tools)} tools):")

    if get_verbosity() == "compact" and len(tools) > always_show * 2:
        # Show first few and last few
        for tool in tools[:always_show]:
            logger.log_agent_monologue(f"      - {tool}")
        logger.log_agent_monologue(
            f"      ... ({len(tools) - always_show * 2} more) ..."
        )
        for tool in tools[-always_show:]:
            logger.log_agent_monologue(f"      - {tool}")
    else:
        # Show all
        for tool in tools:
            logger.log_agent_monologue(f"      - {tool}")

    # Update state
    _smart_state.shown_tool_lists[key] = tools_hash
    _smart_state.show_count[key] = _smart_state.show_count.get(key, 0) + 1


def log_task_list_smart(
    logger: Any, task_summary: str, task_details: list[str], max_shown: int = 3
) -> None:
    """Log task list with smart truncation."""
    logger.log_agent_monologue(f"   📋 {task_summary}")

    if task_details and get_verbosity() != "compact":
        shown = 0
        for detail in task_details:
            if shown >= max_shown and len(task_details) > max_shown + 1:
                remaining = len(task_details) - shown
                logger.log_agent_monologue(f"      ... and {remaining} more tasks")
                break
            logger.log_agent_monologue(f"      {detail}")
            shown += 1


def should_show_detail(detail_type: str, iteration: int = 0) -> bool:
    """Determine if a detail should be shown based on verbosity and iteration."""
    verbosity = get_verbosity()

    if verbosity == "verbose":
        return True
    elif verbosity == "compact":
        # In compact mode, only show important things and first iteration
        return detail_type in ["error", "decision", "result"] or iteration == 0
    else:  # normal
        # In normal mode, show first few iterations then summarize
        return iteration < 3 or detail_type in ["error", "decision", "transition"]


def reset_smart_logging() -> None:
    """Reset smart logging state for new agent execution."""
    _smart_state.reset()
