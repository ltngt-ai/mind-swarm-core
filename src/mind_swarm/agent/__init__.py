"""
Core agent implementation for Mind-Swarm.

This module contains the fundamental agent components that define
what an agent is and how it operates, independent of service-layer
management concerns.
"""

from .agent import Agent
from .agent_session import AgentSession, AgentState
from .config import AgentConfig
from .template_engine import PromptContext, TemplateEngine

__all__ = [
    "Agent",
    "AgentSession",
    "AgentState",
    "AgentConfig",
    "PromptContext",
    "TemplateEngine",
]
