"""
Core agent implementation for Mind-Swarm.

This module contains the fundamental agent components that define
what an agent is and how it operates, independent of service-layer
management concerns.
"""

# Legacy Agent class removed - using M-brain only architecture
from .config import AgentConfig
from .session import AgentSession, AgentState  # Simplified for M-brain
from .template_engine import PromptContext, TemplateEngine

__all__ = [
    "AgentConfig",
    "AgentSession",
    "AgentState",
    "PromptContext",
    "TemplateEngine",
]
