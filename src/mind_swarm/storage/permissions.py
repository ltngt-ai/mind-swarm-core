"""
Storage permissions and access control.

This module provides access control for storage operations based on agent roles,
storage scopes, and security policies.
"""

from ..core.logging import get_logger
from .core import StorageKey, StorageScope

logger = get_logger(__name__)


class StoragePermission:
    """Storage permission levels."""

    READ = "read"
    WRITE = "write"
    DELETE = "delete"
    ADMIN = "admin"


async def check_storage_permission(
    agent_id: str, key: StorageKey, operation: str
) -> bool:
    """
    Check if an agent has permission for a storage operation.

    Args:
        agent_id: ID of the agent requesting access
        key: Storage key being accessed
        operation: Operation being attempted (read, write, delete)

    Returns:
        True if permission is granted, False otherwise
    """
    # For now, implement basic permission logic
    # TODO: Integrate with full permission system

    # System scope requires admin agents
    if key.scope == StorageScope.SYSTEM:
        return _is_admin_agent(agent_id)

    # User scope requires the agent to belong to that user or be admin
    if key.scope == StorageScope.USER:
        user_id = _extract_user_id_from_namespace(key.namespace)
        return _agent_belongs_to_user(agent_id, user_id) or _is_admin_agent(agent_id)

    # Project scope requires the agent to belong to that project
    if key.scope == StorageScope.PROJECT:
        project_id = _extract_project_id_from_namespace(key.namespace)
        return _agent_belongs_to_project(agent_id, project_id)

    # Shared scope allows read by all, write by project members
    if key.scope == StorageScope.SHARED:
        if operation == StoragePermission.READ:
            return True
        # For write/delete, check if agent belongs to any project
        return _agent_has_project_access(agent_id)

    # Default deny (keeping this for completeness even though all enum values are handled)
    return False  # type: ignore[unreachable]


def _is_admin_agent(agent_id: str) -> bool:
    """Check if agent has admin privileges."""
    # TODO: Implement proper admin checking
    # For now, check if agent_id contains 'admin' or is 'system'
    agent_lower = agent_id.lower()
    return "admin" in agent_lower or agent_lower == "system"


def _extract_user_id_from_namespace(namespace: str) -> str:
    """Extract user ID from user namespace."""
    # User namespaces are sanitized, so "users/user-id/settings" becomes "users_user-id_settings"
    # We need to extract the user ID from this format

    # Handle both formats for compatibility
    if "/" in namespace:
        # Original format: "users/user-id/settings"
        parts = namespace.split("/")
        if len(parts) >= 2 and parts[0] == "users":
            return parts[1]
    else:
        # Sanitized format: "users_user-id_settings"
        if namespace.startswith("users_"):
            # Remove "users_" prefix
            remaining = namespace[6:]
            # Find the next underscore which separates user_id from the rest
            # But user_id itself might contain hyphens, so we look for _subspaces or similar
            for suffix in ["_subspaces", "_settings", "_"]:
                if suffix in remaining:
                    return remaining.split(suffix)[0]
            # If no known suffix, return everything after users_
            return remaining

    # Fallback to original logic
    parts = namespace.split("/", 1)
    return parts[0] if parts else namespace


def _extract_project_id_from_namespace(namespace: str) -> str:
    """Extract project ID from project namespace."""
    # Project namespaces are like "project-456/tasks"
    parts = namespace.split("/", 1)
    return parts[0] if parts else namespace


def _agent_belongs_to_user(agent_id: str, user_id: str) -> bool:
    """Check if agent belongs to the specified user."""
    # TODO: Implement proper user-agent relationship checking
    # For now, simple check if agent_id contains user_id or allow test agents

    # Allow test agents
    if agent_id.startswith("test-agent"):
        return True

    # Allow UI agents to access user storage (they act on behalf of users)
    if agent_id.startswith("ui_"):
        return True

    # Allow user assistant agents - they have format "user-{user_id_short}-{sanitized_login}"
    if agent_id.startswith("user-"):
        # Extract the user_id portion from the agent_id
        parts = agent_id.split("-")
        if len(parts) >= 2:
            agent_user_id_short = parts[1]
            # Check if the agent's user_id_short matches the beginning of the full user_id
            return user_id.startswith(agent_user_id_short)

    # Original logic for other agent types
    return user_id in agent_id


def _agent_belongs_to_project(agent_id: str, project_id: str) -> bool:
    """Check if agent belongs to the specified project."""
    # TODO: Implement proper project-agent relationship checking
    # For now, simple check if agent_id contains project_id or allow all for testing
    return (
        project_id in agent_id
        or _is_admin_agent(agent_id)
        or agent_id.startswith("test-agent")
    )  # Allow test agents


def _agent_has_project_access(agent_id: str) -> bool:
    """Check if agent has access to any project."""
    # TODO: Implement proper project access checking
    # For now, allow all non-anonymous agents
    return bool(agent_id and agent_id != "anonymous")


def get_storage_quota(scope: StorageScope, namespace: str) -> int:
    """
    Get storage quota for a scope/namespace in bytes.

    Args:
        scope: Storage scope
        namespace: Namespace within scope

    Returns:
        Quota in bytes (0 = unlimited)
    """
    # Default quotas
    quotas = {
        StorageScope.SYSTEM: 1024 * 1024 * 1024,  # 1GB for system
        StorageScope.USER: 100 * 1024 * 1024,  # 100MB per user
        StorageScope.PROJECT: 500 * 1024 * 1024,  # 500MB per project
        StorageScope.SHARED: 0,  # Unlimited for shared
    }

    return quotas.get(scope, 0)


async def check_storage_quota(
    scope: StorageScope, namespace: str, additional_bytes: int
) -> bool:
    """
    Check if adding additional bytes would exceed quota.

    Args:
        scope: Storage scope
        namespace: Namespace within scope
        additional_bytes: Bytes to be added

    Returns:
        True if within quota, False if would exceed
    """
    quota = get_storage_quota(scope, namespace)

    if quota == 0:  # Unlimited
        return True

    # TODO: Calculate current usage
    current_usage = 0  # Placeholder

    return (current_usage + additional_bytes) <= quota
