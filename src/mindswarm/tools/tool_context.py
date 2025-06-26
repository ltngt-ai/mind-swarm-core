"""
Enhanced context for tool execution with service access.

Provides a structured context that includes agent information, user context,
and direct access to core services via the ServiceRegistry.
"""
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, TYPE_CHECKING
from pathlib import Path

if TYPE_CHECKING:
    from mindswarm.project import Project
    from mindswarm.services.project_service import ProjectService
    from mindswarm.services.agents.agent_manager import AgentManager
    from mindswarm.services.event_service import EventService
    from mindswarm.services.agent_template_service import AgentTemplateService
    from mindswarm.services.ui_agent import UIAgent


@dataclass
class ToolContext:
    """
    Standard context for tool execution with service access.
    
    This replaces the dict-based context with a strongly typed alternative
    that provides direct access to all core services.
    """
    
    # Required fields first
    agent_id: str
    project: 'Project'  # REQUIRED - moved up before optional fields
    
    # Agent information (optional)
    agent_name: Optional[str] = None
    agent_email: Optional[str] = None
    project_id: Optional[str] = None
    
    # User context (for UI agents)
    user_email: Optional[str] = None
    user_id: Optional[str] = None
    
    # Session context
    current_project_id: Optional[str] = None
    
    @property
    def project_path(self) -> Path:
        """Get project path from Project object."""
        return self.project.path
    
    @property
    def path_manager(self) -> Any:
        """Get PathManager from Project object."""
        return self.project.path_manager
    
    # Model information
    model_name: Optional[str] = None
    
    # Additional metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Service access via properties
    
    @property
    def project_service(self) -> 'ProjectService':
        """Get project service from registry."""
        from mindswarm.services.project_service import ProjectService
        from mindswarm.services.service_registry import get_service_registry
        return get_service_registry().get_required(ProjectService)
    
    @property
    def agent_manager(self) -> 'AgentManager':
        """Get agent manager from registry."""
        from mindswarm.services.agents.agent_manager import AgentManager
        from mindswarm.services.service_registry import get_service_registry
        return get_service_registry().get_required(AgentManager)
    
    @property
    def event_service(self) -> 'EventService':
        """Get event service from registry."""
        from mindswarm.services.event_service import EventService
        from mindswarm.services.service_registry import get_service_registry
        return get_service_registry().get_required(EventService)
    
    @property
    def agent_template_service(self) -> 'AgentTemplateService':
        """Get agent template service from registry."""
        from mindswarm.services.agent_template_service import AgentTemplateService
        from mindswarm.services.service_registry import get_service_registry
        return get_service_registry().get_required(AgentTemplateService)
    
    @property
    def ui_agent(self) -> 'UIAgent':
        """Get UI agent from registry."""
        from mindswarm.services.ui_agent import UIAgent
        from mindswarm.services.service_registry import get_service_registry
        return get_service_registry().get_required(UIAgent)
    
    @classmethod
    def from_agent_context(cls, agent_context: Dict[str, Any]) -> 'ToolContext':
        """
        Create ToolContext from AI loop agent context.
        
        Args:
            agent_context: The dictionary context from AI loop
            
        Returns:
            A properly initialized ToolContext
        """
        template_vars = agent_context.get('template_vars', {})
        
        # Get project_path - REQUIRED
        project_path = agent_context.get('project_path')
        if not project_path and template_vars:
            project_path = template_vars.get('project_path')
        
        if not project_path:
            raise ValueError("No project_path in agent context - all agents MUST have a project")
        
        # Create Project object - REQUIRED
        from mindswarm.project import Project
        project = Project(Path(project_path))
        
        return cls(
            agent_id=agent_context.get('agent_id', 'unknown'),
            project=project,  # Required field, placed second
            agent_name=agent_context.get('agent_name'),
            agent_email=agent_context.get('agent_email'),
            project_id=agent_context.get('project_id'),
            user_email=template_vars.get('user_email'),
            user_id=template_vars.get('user_id'),
            current_project_id=agent_context.get('current_project_id'),
            model_name=agent_context.get('model_name'),
            metadata=agent_context
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """
        Convert to dictionary representation.
        
        Returns:
            Dictionary with all context values
        """
        return {
            'agent_id': self.agent_id,
            'agent_name': self.agent_name,
            'agent_email': self.agent_email,
            'project_id': self.project_id,
            'user_email': self.user_email,
            'user_id': self.user_id,
            'current_project_id': self.current_project_id,
            'project_path': str(self.project.path),
            'model_name': self.model_name,
            **self.metadata
        }