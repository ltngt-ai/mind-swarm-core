"""
Utilities for managing persistent M-Brain user agents.

This module provides functions to create and manage M-Brain agents for authenticated users,
including sanitizing user identities to valid agent IDs and managing agent lifecycle.
"""

import re
from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


def sanitize_user_to_agent_id(user_login: str) -> str:
    """
    Sanitize a user login/email to a valid agent ID.

    Agent IDs must be valid RFC2822 local parts and filesystem-safe.

    Args:
        user_login: User login, email, or identifier

    Returns:
        Sanitized agent ID suitable for email addresses and filesystem

    Examples:
        'john.doe@example.com' -> 'john-doe'
        'user+tag@domain.com' -> 'user-tag'
        'user123' -> 'user123'
        'user@domain.co.uk' -> 'user'
    """
    # Extract the local part if it's an email
    if "@" in user_login:
        local_part = user_login.split("@")[0]
    else:
        local_part = user_login

    # Replace non-alphanumeric characters with hyphens
    # Keep only letters, numbers, and hyphens
    sanitized = re.sub(r"[^a-zA-Z0-9-]", "-", local_part)

    # Remove multiple consecutive hyphens
    sanitized = re.sub(r"-+", "-", sanitized)

    # Remove leading/trailing hyphens
    sanitized = sanitized.strip("-")

    # Ensure it starts with alphanumeric (RFC2822 requirement)
    if sanitized and not sanitized[0].isalnum():
        sanitized = "user-" + sanitized

    # Ensure it's not empty
    if not sanitized:
        sanitized = "user"

    # Limit length to reasonable size (64 chars)
    if len(sanitized) > 64:
        sanitized = sanitized[:64].rstrip("-")

    # Ensure it ends with alphanumeric
    if sanitized and not sanitized[-1].isalnum():
        sanitized = sanitized.rstrip("-")
        if not sanitized:
            sanitized = "user"

    return sanitized


async def get_or_create_user_agent(
    agent_manager: Any,
    subspace_service: Any,
    user_id: str,
    user_login: str,
) -> tuple[str, str]:
    """
    Get or create a persistent M-Brain user agent.

    This function ensures each user has a dedicated M-Brain agent in the system subspace.
    The agent persists across WebSocket connections and maintains state.
    This is separate from the user's permanent email address.

    Args:
        agent_manager: Agent manager instance
        subspace_service: Subspace service instance
        user_id: Unique user ID from auth system
        user_login: User login/username

    Returns:
        Tuple of (agent_id, agent_email_address) for the user's M-Brain agent

    Raises:
        Exception: If agent creation fails
    """
    # Create unique agent ID using user_id (first 8 chars) + sanitized login
    user_id_short = user_id[:8]
    login_sanitized = sanitize_user_to_agent_id(user_login)
    agent_id = f"user-{user_id_short}-{login_sanitized}"

    # User agents live in the system subspace, not their own subspace
    # Users can create their own subspaces later
    subspace_name = "system"

    logger.info(f"Setting up user agent: {agent_id} in system subspace")

    # Construct user agent email address (different from user's permanent email)
    from mind_swarm.communication.mailbox import make_email_address

    agent_email_address = make_email_address(agent_id, subspace_name)

    # Check if user agent already exists by looking at agent states
    all_agents = agent_manager.get_agent_states()

    if agent_email_address in all_agents:
        logger.info(f"User agent {agent_email_address} already exists")
        # Don't wake the agent - it will wake when it receives mail
        # The mailbox wake handler is already set up and will handle this
    else:
        # Create new M-Brain user agent in system subspace
        logger.info(f"Creating new M-Brain user agent: {agent_email_address}")

        template_vars = {
            "name": f"User Agent for {user_login}",
            "user_id": user_id,
            "user_login": user_login,
            "subspace_name": subspace_name,
            "role": "Personal assistant and command executor for authenticated user",
            "personality": "Helpful, professional, and efficient assistant",
        }

        try:
            await agent_manager.create_mbrain_in_subspace(
                subspace_name=subspace_name,
                agent_id=agent_id,
                mbrain_type="user_assistant",  # This agent type should exist in runtime
                template_vars=template_vars,
            )

            # Add agent to system subspace (gets its own home directory)
            await subspace_service.add_agent_to_subspace(
                subspace_name=subspace_name,
                agent_id=agent_id,
                is_mayor=False,  # Not mayor of system subspace
            )

            logger.info(f"Created M-Brain user agent: {agent_email_address}")

        except Exception as e:
            logger.error(f"Failed to create user agent {agent_email_address}: {e}")
            raise

    return agent_id, agent_email_address


async def cleanup_user_agent(
    agent_manager: Any,
    agent_id: str,
    email_address: str,
) -> None:
    """
    Cleanup user agent when WebSocket disconnects.

    This puts the agent to sleep but doesn't destroy it, preserving state for future connections.

    Args:
        agent_manager: Agent manager instance
        agent_id: Agent ID to cleanup
        email_address: Agent's email address
    """
    logger.info(f"Cleaning up user agent: {email_address}")

    try:
        # Put agent to sleep to conserve resources
        from mind_swarm.agent.mbrain.mbrain_sleep_wake_manager import (
            manually_sleep_mbrain,
        )

        success = await manually_sleep_mbrain(agent_id)
        if success:
            logger.info(f"User agent {email_address} put to sleep")
        else:
            logger.warning(f"Failed to put user agent {email_address} to sleep")

    except Exception as e:
        logger.error(f"Error cleaning up user agent {email_address}: {e}")
