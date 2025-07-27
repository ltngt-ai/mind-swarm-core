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
    user: Any = None,  # User object for determining base directory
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

    # User agents live in the server's system subspace (not user's directory)
    # This allows them to exist independently of user subspaces for initial communication
    subspace_name = "system"

    logger.info(f"Setting up user agent: {agent_id} in {subspace_name} subspace")

    # Construct user agent email address (different from user's permanent email)
    from mind_swarm.communication.mailbox import make_email_address

    agent_email_address = make_email_address(agent_id, subspace_name)

    # Check if user agent already exists in both agent states and M-Brain lifecycle
    all_agents = agent_manager.get_agent_states()

    # Also check M-Brain lifecycle manager for user-specific agents
    from mind_swarm.agent.mbrain.mbrain_lifecycle import get_lifecycle_manager

    lifecycle_manager = get_lifecycle_manager()
    lifecycle_context = lifecycle_manager.get_agent_context(agent_id)

    if agent_email_address in all_agents or lifecycle_context is not None:
        logger.info(f"User agent {agent_email_address} already exists")
        # Don't wake the agent - it will wake when it receives mail
        # The mailbox wake handler is already set up and will handle this
    else:
        # Create new M-Brain user agent in system subspace
        logger.info(f"Creating new M-Brain user agent: {agent_email_address}")

        # Get the user's base directory if user object is provided
        base_path = None
        if user:
            from mind_swarm.services.path_manager import get_path_manager

            path_manager = get_path_manager()
            base_path = str(path_manager.get_user_base_directory(user))
            logger.info(f"User base directory: {base_path}")

        template_vars = {
            "name": f"User Agent for {user_login}",
            "user_id": user_id,
            "user_login": user_login,
            "subspace_name": subspace_name,
            "role": "Personal assistant and command executor for authenticated user",
            "personality": "Helpful, professional, and efficient assistant",
        }

        if base_path:
            template_vars["base_path"] = base_path

        logger.info(
            f"Creating user assistant {agent_id} with template_vars: {template_vars}"
        )

        try:
            # User agents always live in the server's system subspace
            # Use the global agent manager and subspace service for this
            session = await agent_manager.create_mbrain_in_subspace(
                subspace_name=subspace_name,
                agent_id=agent_id,
                mbrain_type="user_assistant",  # This agent type should exist in runtime
                template_vars=template_vars,
                subspace_service=subspace_service,  # Pass the subspace service
            )

            logger.info(
                f"Created user assistant session, checking agent_context: {session.agent.state.agent_context}"
            )

            # Add agent to system subspace (gets its own home directory)
            # The subspace_service parameter is already the global subspace service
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


async def create_user_mbrain_agent(
    agent_manager: Any,
    subspace_service: Any,
    user: Any,
    agent_id: str,
    template_vars: dict[str, Any],
) -> None:
    """Create an M-Brain agent in the user's directory structure.

    Args:
        agent_manager: Agent manager instance
        subspace_service: User-specific subspace service
        user: User object
        agent_id: Agent ID to create
        template_vars: Template variables for agent creation
    """
    from mind_swarm.utils.user_directories import get_user_subspaces_directory

    subspace_name = "system"

    # Get user's subspaces directory
    user_subspaces_dir = get_user_subspaces_directory(user)

    # Calculate agent home path in user's directory
    agent_home_path = str(user_subspaces_dir / subspace_name / "home" / agent_id)

    # Create M-Brain executor with user-specific path
    from mind_swarm.agent.mbrain import MBrainExecutor
    from mind_swarm.agent.memory.hierarchical_memory import HierarchicalMemory
    from mind_swarm.communication.mailbox import make_email_address

    # Get M-brain config
    mbrain_config = agent_manager.mbrain_registry.get_config("user_assistant")
    if not mbrain_config:
        raise ValueError("Unknown M-brain type: user_assistant")

    executor = MBrainExecutor(
        mbrain_config=mbrain_config,
        hierarchical_memory=HierarchicalMemory(),
    )

    # Setup the executor with user-specific home path
    await executor.setup(
        subspace_name=subspace_name,
        agent_id=agent_id,
        agent_email=make_email_address(agent_id, subspace_name),
        agent_config={
            "model_name": mbrain_config.default_ai_config.get("model"),
            "context_length": mbrain_config.default_ai_config.get(
                "context_length", 131072
            ),
            "provider": mbrain_config.default_ai_config.get("provider", "openrouter"),
            "temperature": mbrain_config.default_ai_config.get("temperature", 0.5),
            "max_tokens": mbrain_config.default_ai_config.get("max_tokens", 4096),
        },
    )

    # Register with lifecycle system using user's path
    from mind_swarm.agent.mbrain.mbrain_lifecycle import get_lifecycle_manager

    lifecycle_manager = get_lifecycle_manager()
    await lifecycle_manager.create_agent(
        agent_id=agent_id,
        subspace_name=subspace_name,
        agent_email=make_email_address(agent_id, subspace_name),
        agent_home_path=agent_home_path,
        priority=1,
    )

    # Register mailbox for the agent
    from datetime import datetime, timezone

    from mind_swarm.communication.mailbox import get_mailbox

    mailbox = get_mailbox()
    mailbox.register_mailbox(
        email_address=make_email_address(agent_id, subspace_name),
        agent_id=agent_id,
        project_id=subspace_name,  # Using subspace_name as project_id for now
        metadata={
            "agent_type": "user_assistant",
            "is_mbrain": True,
            "created_at": datetime.now(timezone.utc),
        },
    )

    # Associate executor with lifecycle context
    context = lifecycle_manager.get_agent_context(agent_id)
    if context:
        context.executor_instance = executor
        logger.info(
            f"Registered M-brain agent {agent_id} with user-specific lifecycle system"
        )
    else:
        logger.warning(f"Failed to get lifecycle context for agent {agent_id}")

    # Add agent to user's system subspace
    await subspace_service.add_agent_to_subspace(
        subspace_name=subspace_name,
        agent_id=agent_id,
        is_mayor=False,  # Not mayor of system subspace
    )

    logger.info(
        f"Created M-Brain user agent {agent_id} in user directory: {user_subspaces_dir}"
    )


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
