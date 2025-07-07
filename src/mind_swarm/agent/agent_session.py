"""
Agent session management types and utilities.

This module contains the AgentState enum and AgentSession dataclass
that represent the state and session information for agents.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

# Avoid circular import - Agent type is used only for type hints
from typing import TYPE_CHECKING, Any

from mind_swarm.agent.ai_execution.ai_loop import AILoop
from mind_swarm.agent.memory.agent_context import AgentContext

if TYPE_CHECKING:
    from mind_swarm.agent.agent import Agent


class AgentState(Enum):
    """States an agent can be in."""

    IDLE = "idle"  # Waiting for mail
    ACTIVE = "active"  # Processing
    PAUSED = "paused"  # Paused for maintenance (e.g., context management)
    RESUMING = "resuming"  # Resuming from pause
    STOPPED = "stopped"  # Terminated


@dataclass
class AgentSession:
    """Represents an agent session following agent-first principles."""

    agent_id: str
    agent_type: str
    project_id: str
    agent: "Agent"
    ai_loop: AILoop
    context: AgentContext
    state: AgentState = AgentState.IDLE
    background_task: asyncio.Task | None = None
    created_at: datetime = field(default_factory=datetime.now)
    last_active: datetime = field(default_factory=datetime.now)
    last_mail_check: datetime = field(default_factory=datetime.now)
    error_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    is_complete: bool = False  # Agent has completed its purpose
    completion_reason: str | None = None  # Why the agent completed
    enhancement: Any | None = None  # Runtime enhancement instance
