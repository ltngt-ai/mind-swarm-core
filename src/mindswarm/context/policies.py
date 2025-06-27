"""Context management policies for different agent types.

This module defines policies that control how agent contexts are managed,
including when they should be reset, how many messages to retain, and
idle timeout settings.
"""

from dataclasses import dataclass
from datetime import timedelta
from typing import Optional


@dataclass
class ContextPolicy:
    """Defines context management policy for an agent type.
    
    Attributes:
        max_age: Maximum age before context reset
        max_messages: Maximum messages before context reset
        reset_on_idle: Reset context after idle period
        preserve_system_prompt: Keep system prompt on reset
    """
    
    max_age: Optional[timedelta] = None
    max_messages: Optional[int] = None
    reset_on_idle: Optional[timedelta] = None
    preserve_system_prompt: bool = True


# Define policies for different agent types
AGENT_CONTEXT_POLICIES = {
    # AUTH agents are extremely forgetful - they just process login/logout
    "auth": ContextPolicy(
        max_age=timedelta(minutes=2),       # Reset every 2 minutes
        max_messages=10,                    # Or after 10 messages
        reset_on_idle=timedelta(seconds=60),  # Or after 60 seconds idle
        preserve_system_prompt=True
    ),
    
    # UI agents are also very forgetful - they're just mail routers
    "ui": ContextPolicy(
        max_age=timedelta(minutes=5),       # Reset every 5 minutes
        max_messages=20,                    # Or after 20 messages
        reset_on_idle=timedelta(minutes=2),   # Or after 2 minutes idle
        preserve_system_prompt=True
    ),
    
    # Project managers need longer memory
    "project_manager": ContextPolicy(
        max_age=timedelta(days=7),          # Weekly reset
        max_messages=1000,                  # Or after 1000 messages
        reset_on_idle=None,                 # No idle reset
        preserve_system_prompt=True
    ),
    
    # Task managers also need good memory
    "task_manager": ContextPolicy(
        max_age=timedelta(days=3),          # Reset every 3 days
        max_messages=500,                   # Or after 500 messages
        reset_on_idle=timedelta(days=1),    # Or after 1 day idle
        preserve_system_prompt=True
    ),
    
    # Default policy for other agents
    "default": ContextPolicy(
        max_age=timedelta(days=7),          # Weekly reset
        max_messages=None,                  # No message limit
        reset_on_idle=None,                 # No idle reset
        preserve_system_prompt=True
    )
}


def get_agent_type_from_id(agent_id: str) -> str:
    """Extract agent type from agent ID.
    
    Agent IDs follow the pattern: {type}_{identifier}
    e.g., auth_agent, ui_12345, project_manager_abc123
    
    Args:
        agent_id: The agent's ID
        
    Returns:
        The agent type or 'default' if not determinable
    """
    if not agent_id:
        return "default"
    
    # Special case for auth agent (doesn't follow pattern)
    if agent_id == "auth":
        return "auth"
    
    # Extract type from ID pattern
    parts = agent_id.split('_', 1)
    if len(parts) >= 2:
        agent_type = parts[0]
        # Handle multi-word types like project_manager
        if agent_type == "project" and agent_id.startswith("project_manager"):
            return "project_manager"
        elif agent_type == "task" and agent_id.startswith("task_manager"):
            return "task_manager"
        return agent_type
    
    return "default"


def get_policy_for_agent(agent_id: str) -> ContextPolicy:
    """Get the context policy for a specific agent.
    
    Args:
        agent_id: The agent's ID
        
    Returns:
        The appropriate ContextPolicy
    """
    agent_type = get_agent_type_from_id(agent_id)
    return AGENT_CONTEXT_POLICIES.get(agent_type, AGENT_CONTEXT_POLICIES["default"])