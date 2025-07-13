"""
Enhanced context for tool execution with service access.

Provides a structured context that includes agent information, user context,
and direct access to core services via the ServiceRegistry.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional, Union

if TYPE_CHECKING:
    from mind_swarm.agent.ai_execution.ai_config import AgentContext
    from mind_swarm.services.agents.agent_manager import AgentManager
    from mind_swarm.services.event_service import EventService
    from mind_swarm.services.project_service import ProjectService
    from mind_swarm.tools.tool_storage import ToolStorage


@dataclass
class ToolContext:
    """
    Standard context for tool execution with service access.

    This replaces the dict-based context with a strongly typed alternative
    that provides direct access to all core services.
    """

    # Required fields
    agent_id: str

    # Agent information (optional)
    agent_name: str | None = None
    agent_email: str | None = None
    agent_type: str | None = None
    project_id: str | None = None

    # User context (for UI agents)
    user_email: str | None = None
    user_id: str | None = None

    # Session context
    current_project_id: str | None = None

    # Project path (optional for now during migration)
    project_path: Path | None = None

    # Model information
    model_name: str | None = None

    # Additional metadata
    metadata: dict[str, Any] = field(default_factory=dict)

    # M-brain specific state (None for non-mbrain agents)
    mbrain_state: Any = None

    # Service access via properties

    @property
    def project_service(self) -> Optional["ProjectService"]:
        """Get project service from registry."""
        try:
            from mind_swarm.services.project_service import ProjectService
            from mind_swarm.services.service_registry import get_service_registry

            return get_service_registry().get(ProjectService)
        except ImportError:
            return None

    @property
    def agent_manager(self) -> Optional["AgentManager"]:
        """Get agent manager from registry."""
        try:
            from mind_swarm.services.agents.agent_manager import AgentManager
            from mind_swarm.services.service_registry import get_service_registry

            return get_service_registry().get(AgentManager)
        except ImportError:
            return None

    @property
    def event_service(self) -> Optional["EventService"]:
        """Get event service from registry."""
        try:
            from mind_swarm.services.event_service import EventService
            from mind_swarm.services.service_registry import get_service_registry

            return get_service_registry().get(EventService)
        except ImportError:
            return None

    @property
    def storage(self) -> Optional["ToolStorage"]:
        """Get storage interface for tools."""
        try:
            from mind_swarm.services.service_registry import get_service_registry
            from mind_swarm.storage.service import StorageService
            from mind_swarm.tools.tool_storage import ToolStorage

            storage_service = get_service_registry().get(StorageService)
            if not storage_service:
                return None

            return ToolStorage(
                agent_id=self.agent_id,
                project_id=self.project_id,
                user_id=self.user_id,
                storage_service=storage_service,
            )
        except ImportError:
            return None

    @classmethod
    def from_agent_context(
        cls, agent_context: Union[dict[str, Any], "AgentContext"]
    ) -> "ToolContext":
        """
        Create ToolContext from AI loop agent context.

        Args:
            agent_context: The dictionary context from AI loop

        Returns:
            A properly initialized ToolContext
        """
        template_vars = agent_context.get("template_vars", {})

        # Get project_path if available
        project_path = agent_context.get("project_path")
        if not project_path and template_vars:
            project_path = template_vars.get("project_path")

        # Extract values with proper type handling
        agent_id = agent_context.get("agent_id", "unknown")
        agent_email = agent_context.get("agent_email")
        agent_type = agent_context.get("agent_type")
        project_id = agent_context.get("project_id")
        user_email = agent_context.get("user_email") or template_vars.get("user_email")
        user_id = agent_context.get("user_id") or template_vars.get("user_id")

        return cls(
            agent_id=agent_id if isinstance(agent_id, str) else "unknown",
            agent_name=None,  # agent_name not in AgentContext
            agent_email=agent_email if isinstance(agent_email, str) else None,
            agent_type=agent_type if isinstance(agent_type, str) else None,
            project_id=project_id if isinstance(project_id, str) else None,
            project_path=Path(project_path)
            if project_path and isinstance(project_path, str | Path)
            else None,
            user_email=user_email if isinstance(user_email, str) else None,
            user_id=user_id if isinstance(user_id, str) else None,
            current_project_id=None,  # Not in AgentContext
            model_name=None,  # Not in AgentContext
            metadata=dict(agent_context) if isinstance(agent_context, dict) else {},
        )

    def to_dict(self) -> dict[str, Any]:
        """
        Convert to dictionary representation.

        Returns:
            Dictionary with all context values
        """
        result = {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "agent_email": self.agent_email,
            "agent_type": self.agent_type,
            "project_id": self.project_id,
            "user_email": self.user_email,
            "user_id": self.user_id,
            "current_project_id": self.current_project_id,
            "model_name": self.model_name,
        }

        if self.project_path:
            result["project_path"] = str(self.project_path)

        result.update(self.metadata)
        return result
