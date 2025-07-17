"""
Minimal agent session and state management for M-brain architecture.

This module provides simplified session management focused on M-brain agents.
Legacy session complexity has been removed in favor of the M-brain model.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class AgentState(Enum):
    """Basic agent states for M-brain agents."""

    IDLE = "idle"
    ACTIVE = "active"
    PAUSED = "paused"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass
class AgentSession:
    """Simplified agent session for M-brain agents."""

    agent_id: str
    project_id: str  # Will be subspace_name in practice
    agent: Any  # M-brain executor
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_active_at: datetime | None = None
    state: AgentState = AgentState.IDLE

    # Session metadata
    metadata: dict[str, Any] = field(default_factory=dict)

    # Compatibility fields for existing code
    is_complete: bool = False
    completion_reason: str | None = None
    error_count: int = 0
    background_task: Any = None
    context: Any = None  # For compatibility with legacy code

    def mark_active(self) -> None:
        """Mark session as active."""
        self.state = AgentState.ACTIVE
        self.last_active_at = datetime.now(timezone.utc)

    def mark_idle(self) -> None:
        """Mark session as idle."""
        self.state = AgentState.IDLE
        self.last_active_at = datetime.now(timezone.utc)

    def mark_error(self, reason: str = "Unknown error") -> None:
        """Mark session as having an error."""
        self.state = AgentState.ERROR
        self.completion_reason = reason
        self.error_count += 1
        self.last_active_at = datetime.now(timezone.utc)
