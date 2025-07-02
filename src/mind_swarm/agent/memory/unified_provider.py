"""
Unified Context Provider

Provides unified contexts for agents and tools, replacing the fragmented
context providers throughout the system.
"""

import hashlib
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from ...core.logging import get_logger
from ...services.service_registry import ServiceRegistry
from .provider import ContextProvider
from .unified_context import Message, Permission, UnifiedContext

logger = get_logger(__name__)


class UnifiedContextProvider(ContextProvider):
    """
    Provider for unified contexts that combines all context needs.

    This replaces multiple context providers and managers with a single,
    consistent interface.
    """

    def __init__(self, service_registry: ServiceRegistry):
        """Initialize the unified context provider."""
        self.service_registry = service_registry
        self._contexts: dict[str, UnifiedContext] = {}

    def get_or_create_context(
        self,
        agent_id: str,
        project_id: str,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> UnifiedContext:
        """Get existing context or create a new one."""
        # Use agent_id as the primary key for now
        context_key = agent_id

        if context_key not in self._contexts:
            # Create new context with appropriate permissions
            context = UnifiedContext(
                agent_id=agent_id,
                project_id=project_id,
                user_id=user_id,
                session_id=session_id,
                services=self.service_registry,
            )

            # Set default permissions based on agent type
            self._set_default_permissions(context)

            # Set initial metadata
            now = datetime.now(timezone.utc)
            context.set_metadata("created_at", now)
            context.set_metadata("last_activity", now)
            context.set_metadata("reset_count", 0)

            # Set project metadata
            if project_id:
                # Get workspace path from project
                try:
                    # Get project service through registry
                    from mind_swarm.services.project_service import ProjectService

                    project_service = self.service_registry.get(ProjectService)
                    if project_service:
                        projects = project_service.list_projects()
                        project = next(
                            (p for p in projects if p.id == project_id), None
                        )
                        if project and hasattr(project, "workspace"):
                            context.set_metadata(
                                "workspace_path", str(project.workspace)
                            )
                            context.set_metadata("project_path", str(project.path))
                except Exception as e:
                    logger.warning(f"Failed to get project info: {e}")

            self._contexts[context_key] = context

        return self._contexts[context_key]

    def get_messages(self, agent_id: str) -> list[Message]:
        """Get messages for an agent (ContextProvider interface)."""
        context = self._contexts.get(agent_id)
        if context:
            return context.get_messages()
        return []

    def add_message(self, agent_id: str, message: Message) -> None:
        """Add a message to an agent's context (ContextProvider interface)."""
        if agent_id in self._contexts:
            self._contexts[agent_id].add_message(message)

    def clear_messages(self, agent_id: str) -> None:
        """Clear messages for an agent (ContextProvider interface)."""
        if agent_id in self._contexts:
            self._contexts[agent_id].clear_messages()

    def _set_default_permissions(self, context: UnifiedContext) -> None:
        """Set default permissions based on agent type."""
        agent_id = context.agent_id

        # Basic permissions for all agents
        context.permissions.add(Permission.SEND_MAIL)
        context.permissions.add(Permission.READ_WORKSPACE)

        # Additional permissions based on agent type
        if agent_id.startswith("ui"):
            # UI agents can create agents and projects
            context.permissions.add(Permission.CREATE_AGENT)
            context.permissions.add(Permission.MANAGE_PROJECT)
            context.permissions.add(Permission.WRITE_WORKSPACE)
        elif "manager" in agent_id:
            # Manager agents can write and manage
            context.permissions.add(Permission.WRITE_WORKSPACE)
            context.permissions.add(Permission.MANAGE_PROJECT)
        elif "worker" in agent_id:
            # Worker agents can write and execute
            context.permissions.add(Permission.WRITE_WORKSPACE)
            context.permissions.add(Permission.EXECUTE_CODE)

        # Web access for specific agents
        if any(x in agent_id for x in ["research", "web", "fetch"]):
            context.permissions.add(Permission.ACCESS_WEB)

    def track_file(self, agent_id: str, file_path: str, content: str) -> None:
        """Track a file reference in the agent's context."""
        if agent_id not in self._contexts:
            return

        context = self._contexts[agent_id]

        # Calculate content hash
        content_hash = hashlib.sha256(content.encode()).hexdigest()

        # Track the file
        context.track_file(path=file_path, content_hash=content_hash, size=len(content))

    def register_dynamic_content(
        self, agent_id: str, name: str, provider: Callable[[], Any]
    ) -> None:
        """Register a dynamic content provider for an agent."""
        if agent_id in self._contexts:
            self._contexts[agent_id].register_dynamic_provider(name, provider)

    def cleanup_stale_contexts(self, max_age_hours: int = 24) -> int:
        """Remove contexts that haven't been used recently."""
        # Note: This is now handled by the policy service
        # This method remains for backward compatibility
        return 0

    def get_context(self, agent_id: str) -> UnifiedContext | None:
        """Get context for a specific agent."""
        return self._contexts.get(agent_id)

    def get_all_contexts(self) -> dict[str, UnifiedContext]:
        """Get all managed contexts.

        Returns:
            Dictionary mapping agent_id to UnifiedContext
        """
        return self._contexts.copy()

    def reset_agent_context(self, agent_id: str, preserve_system: bool = True) -> bool:
        """Reset an agent's context based on policy.

        Args:
            agent_id: The agent ID
            preserve_system: Whether to preserve system messages

        Returns:
            True if reset was performed
        """
        context = self._contexts.get(agent_id)
        if not context:
            return False

        logger.info(
            f"Resetting context for agent {agent_id} (preserve_system={preserve_system})"
        )
        context.reset_conversation(preserve_system=preserve_system)
        return True

    def get_context_stats(self) -> dict[str, Any]:
        """Get statistics about managed contexts."""
        total_messages = sum(len(ctx.messages) for ctx in self._contexts.values())
        total_files = sum(len(ctx.tracked_files) for ctx in self._contexts.values())

        return {
            "active_contexts": len(self._contexts),
            "total_messages": total_messages,
            "total_tracked_files": total_files,
            "contexts_by_project": self._group_by_project(),
        }

    def _group_by_project(self) -> dict[str, int]:
        """Group contexts by project."""
        by_project: dict[str, int] = {}
        for ctx in self._contexts.values():
            project = ctx.project_id or "none"
            by_project[project] = by_project.get(project, 0) + 1
        return by_project
