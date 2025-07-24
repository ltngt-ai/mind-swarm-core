"""
Utilities for managing user-specific directory structures.

This module provides functions to get and configure user-specific base directories
for subspaces, allowing each user to have their own isolated workspace.

NOTE: This module is being migrated to use the centralized PathManager service.
New code should use PathManager directly instead of these utility functions.
"""

from pathlib import Path
from typing import Any

from mind_swarm.auth.models import User
from mind_swarm.core.logging import get_logger
from mind_swarm.core.settings import get_settings

logger = get_logger(__name__)


def get_user_base_directory(user: User) -> Path:
    """Get the base directory for a user's subspaces.

    This checks the user's settings for a custom base directory,
    falling back to a default pattern if none is configured.

    Args:
        user: User object with settings

    Returns:
        Path to the user's base directory for subspaces
    """
    # Check if user has a custom base directory configured
    custom_base = user.settings.get("base_directory")
    if custom_base:
        logger.info(
            f"Using custom base directory for user {user.username}: {custom_base}"
        )
        return Path(custom_base).expanduser().resolve()

    # Fall back to default pattern: ~/mind-swarm-{username}
    # Use the first part of username before @ if it looks like an email
    username_part = (
        user.username.split("@")[0] if "@" in user.username else user.username
    )
    # Sanitize username for filesystem safety
    safe_username = username_part.replace(".", "-").replace(" ", "-").lower()

    default_base = Path(f"~/mind-swarm-{safe_username}").expanduser().resolve()
    logger.info(
        f"Using default base directory for user {user.username}: {default_base}"
    )
    return default_base


def set_user_base_directory(user: User, base_directory: str) -> None:
    """Set a custom base directory for a user.

    Args:
        user: User object to update
        base_directory: Path to the base directory (can use ~ for home)
    """
    user.settings["base_directory"] = base_directory
    logger.info(f"Set custom base directory for user {user.username}: {base_directory}")


def get_user_subspaces_directory(user: User) -> Path:
    """Get the subspaces directory for a user.

    This is where all of the user's subspaces will be created.

    Args:
        user: User object

    Returns:
        Path to the user's subspaces directory
    """
    base_dir = get_user_base_directory(user)
    subspaces_dir = base_dir / "subspaces"

    # Ensure the directory exists
    subspaces_dir.mkdir(parents=True, exist_ok=True)

    return subspaces_dir


def get_global_subspaces_directory() -> Path:
    """Get the global subspaces directory for system agents.

    System agents (like ROOT) still use the global directory.

    Returns:
        Path to the global subspaces directory
    """
    settings = get_settings()
    return Path(settings.subspaces_dir).expanduser().resolve()


def create_user_subspace_service(user: User) -> Any:
    """Create a SubspaceService instance for a specific user.

    Args:
        user: User object

    Returns:
        SubspaceService configured for the user's directory
    """
    from mind_swarm.services.service_registry import get_service_registry
    from mind_swarm.services.subspace_service import SubspaceService
    from mind_swarm.storage import StorageService

    # Get user's subspaces directory
    user_subspaces_dir = get_user_subspaces_directory(user)

    # Get services from registry
    registry = get_service_registry()
    storage_service = registry.get(StorageService)
    if not storage_service:
        raise RuntimeError("StorageService not available in registry")

    # Get agent manager if available (needed for mayor creation)
    from mind_swarm.services.agents.agent_manager import AgentManager

    agent_manager = registry.get(AgentManager)

    # Create user-specific subspace service with user_id for proper storage isolation
    # Use the system_email as requester if available (this is the agent's email)
    requester = getattr(user, "system_email", None) or user.user_id
    return SubspaceService(
        storage_service,
        user_subspaces_dir,
        agent_manager=agent_manager,
        user_id=user.user_id,
        requester=requester,
    )


def ensure_user_workspace(user: User) -> None:
    """Ensure a user's workspace structure exists.

    Creates the base directory and subspaces directory if they don't exist.
    Also registers the workspace with the PathManager.

    Args:
        user: User object
    """
    from mind_swarm.services.path_manager import get_path_manager

    base_dir = get_user_base_directory(user)
    subspaces_dir = get_user_subspaces_directory(user)

    # Register with PathManager for centralized management
    path_manager = get_path_manager()
    path_manager.register_user_workspace(
        user_id=user.user_id, username=user.username, base_path=base_dir
    )

    logger.info(f"Ensured workspace for user {user.username} at {base_dir}")
    logger.debug(f"User subspaces directory: {subspaces_dir}")
