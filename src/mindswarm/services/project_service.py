"""
Project service layer for managing projects directly.
Replaces WorkspaceService - projects are now first-class entities.
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import uuid

from mindswarm.core.structured_logging import get_logger

logger = get_logger(__name__)


class Project:
    """Project model with agent persistence."""
    
    def __init__(self, **kwargs):
        self.id = kwargs.get('id') or str(uuid.uuid4())
        self.name = kwargs.get('name', '')
        self.path = kwargs.get('path', '')
        self.created_at = kwargs.get('created_at', datetime.now(timezone.utc))
        self.last_accessed_at = kwargs.get('last_accessed_at', datetime.now(timezone.utc))
        self.description = kwargs.get('description', '')
        self.is_system = kwargs.get('is_system', False)
        self.settings = kwargs.get('settings', {})
        self.agents = kwargs.get('agents', {})
        
        # Ensure datetime objects
        if isinstance(self.created_at, str):
            self.created_at = datetime.fromisoformat(self.created_at)
        if isinstance(self.last_accessed_at, str):
            self.last_accessed_at = datetime.fromisoformat(self.last_accessed_at)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization - REGISTRY DATA ONLY."""
        return {
            'id': self.id,
            'name': self.name,
            'path': self.path,
            'created_at': self.created_at.isoformat(),
            'last_accessed_at': self.last_accessed_at.isoformat(),
            'description': self.description,
            'is_system': self.is_system,
            'settings': self.settings
            # NOTE: agents data is NOT persisted in registry - it belongs in project's .mindswarm folder
        }


class ProjectService:
    """Service for managing projects directly without workspace layer."""
    
    # System project ID - well-known constant
    SYSTEM_PROJECT_ID = "00000000-0000-0000-0000-000000000000"
    
    def __init__(self, data_dir: str = "~/.mindswarm/data"):
        """Initialize project service with data directory."""
        self.data_dir = Path(data_dir).expanduser()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.projects_file = self.data_dir / "projects.json"
        self._projects: Dict[str, Project] = {}
        self._load_projects()
        self._ensure_system_project()
        
    def _load_projects(self):
        """Load projects from storage."""
        if self.projects_file.exists():
            try:
                with open(self.projects_file, 'r') as f:
                    data = json.load(f)
                    for project_id, project_data in data.items():
                        self._projects[project_id] = Project(**project_data)
                logger.info(f"Loaded {len(self._projects)} projects")
            except Exception as e:
                logger.error(f"Failed to load projects from {self.projects_file}: {e}")
                self._projects = {}
                
    def _save_projects(self):
        """Save projects to storage."""
        try:
            data = {}
            for project_id, project in self._projects.items():
                data[project_id] = project.to_dict()
            
            with open(self.projects_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save projects: {e}")
            
    def _ensure_system_project(self):
        """Ensure the system project exists for infrastructure agents."""
        if self.SYSTEM_PROJECT_ID not in self._projects:
            system_project = Project(
                id=self.SYSTEM_PROJECT_ID,
                name="System",
                path=str(self.data_dir / "system"),
                description="System project for infrastructure agents",
                is_system=True,
                settings={
                    "hidden": True,
                    "protected": True
                }
            )
            self._projects[self.SYSTEM_PROJECT_ID] = system_project
            self._save_projects()
            logger.info("Created system project")
        else:
            system_project = self._projects[self.SYSTEM_PROJECT_ID]
            
        # Always ensure system project directory structure exists
        # (it might have been deleted or this might be first run after loading from file)
        self._initialize_project_directory(system_project)
            
    def list_projects(self, include_system: bool = False) -> List[Project]:
        """Get all projects.
        
        Args:
            include_system: Whether to include the system project
            
        Returns:
            List of projects
        """
        projects = list(self._projects.values())
        if not include_system:
            projects = [p for p in projects if not p.is_system]
        return projects
        
    def get_project(self, project_id: str) -> Optional[Project]:
        """Get a project by ID.
        
        Returns None if not found instead of raising exception.
        """
        return self._projects.get(project_id)
        
    def create_project(self, name: str, path: str, description: str = "") -> Project:
        """Create a new project."""
        # Check if project already exists at this path
        for project in self._projects.values():
            if project.path == path:
                logger.warning(f"Project already exists at path: {path}")
                return project
                
        project = Project(
            name=name,
            path=path,
            description=description
        )
        
        self._projects[project.id] = project
        self._save_projects()
        
        # Create .mindswarm directory and project.json
        self._initialize_project_directory(project)
        
        logger.info(f"Created project: {project.id} at {path}")
        return project
        
    def import_project(self, path: str) -> Optional[Project]:
        """Import an existing project from a directory.
        
        Args:
            path: Path to the project directory
            
        Returns:
            Project if successful, None if failed
        """
        project_path = Path(path).expanduser().resolve()
        project_json_path = project_path / ".mindswarm" / "project.json"
        
        if not project_json_path.exists():
            logger.error(f"No .mindswarm/project.json found at {path}")
            return None
            
        try:
            with open(project_json_path, 'r') as f:
                project_data = json.load(f)
                
            # Use existing ID if present, otherwise generate new one
            project_id = project_data.get('id') or str(uuid.uuid4())
            
            # Check if already imported
            if project_id in self._projects:
                logger.warning(f"Project {project_id} already imported")
                return self._projects[project_id]
                
            project = Project(
                id=project_id,
                name=project_data.get('name', project_path.name),
                path=str(project_path),
                description=project_data.get('description', 'Imported project'),
                created_at=project_data.get('created_at'),
                settings=project_data.get('settings', {})
            )
            
            self._projects[project.id] = project
            self._save_projects()
            
            # Update project.json with any missing fields
            self._update_project_json(project)
            
            logger.info(f"Imported project: {project.id} from {path}")
            return project
            
        except Exception as e:
            logger.error(f"Failed to import project from {path}: {e}")
            return None
            
    def update_project(self, project_id: str, **kwargs) -> Optional[Project]:
        """Update project fields.
        
        Args:
            project_id: Project ID
            **kwargs: Fields to update (name, description, settings, etc.)
            
        Returns:
            Updated project or None if not found
        """
        project = self._projects.get(project_id)
        if not project:
            return None
            
        # Update allowed fields
        if 'name' in kwargs:
            project.name = kwargs['name']
        if 'description' in kwargs:
            project.description = kwargs['description']
        if 'settings' in kwargs:
            project.settings.update(kwargs['settings'])
            
        project.last_accessed_at = datetime.now(timezone.utc)
        
        self._save_projects()
        self._update_project_json(project)
        
        return project
        
    def delete_project(self, project_id: str) -> bool:
        """Delete a project.
        
        Note: This only removes the project from the service.
        It does NOT delete the project directory or files.
        
        Returns:
            True if deleted, False if not found or system project
        """
        project = self._projects.get(project_id)
        if not project:
            return False
            
        if project.is_system:
            logger.warning("Cannot delete system project")
            return False
            
        del self._projects[project_id]
        self._save_projects()
        
        logger.info(f"Removed project: {project_id}")
        return True
        
    def update_agent_registry(self, project_id: str, agent_type: str, agent_data: Dict[str, Any]):
        """Update the agent registry for a project - stores in PROJECT'S .mindswarm folder.
        
        Args:
            project_id: Project ID
            agent_type: Type of agent (project_manager, task_managers, team_members)
            agent_data: Agent data to store
        """
        project = self._projects.get(project_id)
        if not project:
            logger.warning(f"Project {project_id} not found for agent update")
            return
            
        # Check if we should persist agent state
        if not project.settings.get("persist_agents", True):
            logger.debug(f"Skipping agent persistence for project {project_id} (persist_agents=False)")
            return
            
        # Store agent data in the PROJECT'S .mindswarm folder, not server registry
        try:
            project_path = Path(project.path)
            mindswarm_dir = project_path / ".mindswarm"
            mindswarm_dir.mkdir(parents=True, exist_ok=True)
            
            agents_file = mindswarm_dir / "agents.json"
            
            # Load existing agents data from project
            agents_data = {}
            if agents_file.exists():
                try:
                    with open(agents_file, 'r') as f:
                        agents_data = json.load(f)
                except Exception as e:
                    logger.warning(f"Failed to load agents data from {agents_file}: {e}")
                    agents_data = {}
            
            # Update agent data
            if agent_type not in agents_data:
                agents_data[agent_type] = {}
                
            agent_id = agent_data.get('agent_id')
            if agent_id:
                agents_data[agent_type][agent_id] = agent_data
                
                # Save back to PROJECT'S agents.json
                with open(agents_file, 'w') as f:
                    json.dump(agents_data, f, indent=2)
                    
                logger.debug(f"Updated agent {agent_id} in {agents_file}")
                
        except Exception as e:
            logger.error(f"Failed to update agent registry for project {project_id}: {e}")
            
    def get_project_agents(self, project_id: str) -> Dict[str, Any]:
        """Get all agents registered for a project - reads from PROJECT'S .mindswarm folder.
        
        Returns:
            Dictionary of agent registries by type
        """
        project = self._projects.get(project_id)
        if not project:
            return {}
            
        # Read agents data from PROJECT'S .mindswarm/agents.json
        try:
            project_path = Path(project.path)
            agents_file = project_path / ".mindswarm" / "agents.json"
            
            if agents_file.exists():
                with open(agents_file, 'r') as f:
                    return json.load(f)
            else:
                return {}
        except Exception as e:
            logger.warning(f"Failed to load agents data for project {project_id}: {e}")
            return {}
        
    def _initialize_project_directory(self, project: Project):
        """Initialize .mindswarm directory structure for a project."""
        project_path = Path(project.path)
        # Ensure the project directory itself exists
        project_path.mkdir(parents=True, exist_ok=True)
        
        mindswarm_dir = project_path / ".mindswarm"
        mindswarm_dir.mkdir(parents=True, exist_ok=True)
        
        # Create subdirectories
        (mindswarm_dir / "tasks").mkdir(exist_ok=True)
        (mindswarm_dir / "agents").mkdir(exist_ok=True)
        (mindswarm_dir / "logs").mkdir(exist_ok=True)
        
        # Write project.json
        self._update_project_json(project)
        
    def _update_project_json(self, project: Project):
        """Update the project.json file in the project directory."""
        project_json_path = Path(project.path) / ".mindswarm" / "project.json"
        
        try:
            project_data = {
                "id": project.id,
                "name": project.name,
                "path": project.path,
                "mindswarm_path": str(Path(project.path) / ".mindswarm"),
                "created_at": project.created_at.isoformat(),
                "last_accessed_at": project.last_accessed_at.isoformat(),
                "description": project.description,
                "settings": project.settings,
                "agents": project.agents,
                "is_system": project.is_system
            }
            
            with open(project_json_path, 'w') as f:
                json.dump(project_data, f, indent=2)
                
        except Exception as e:
            logger.error(f"Failed to update project.json for {project.id}: {e}")
            
    def migrate_from_workspaces(self, workspaces_file: Path):
        """Migrate projects from old workspace system.
        
        Args:
            workspaces_file: Path to workspaces.json file
        """
        if not workspaces_file.exists():
            logger.info("No workspaces.json to migrate")
            return
            
        try:
            with open(workspaces_file, 'r') as f:
                workspaces_data = json.load(f)
                
            migrated = 0
            for workspace_id, workspace_data in workspaces_data.items():
                workspace_name = workspace_data.get('name', 'Unknown')
                project_paths = workspace_data.get('project_paths', [])
                
                for project_path in project_paths:
                    project = self.import_project(project_path)
                    if project:
                        # Add workspace info to project metadata for UI migration
                        if 'migration_info' not in project.settings:
                            project.settings['migration_info'] = {}
                        project.settings['migration_info']['workspace_id'] = workspace_id
                        project.settings['migration_info']['workspace_name'] = workspace_name
                        migrated += 1
                        
            self._save_projects()
            logger.info(f"Migrated {migrated} projects from workspaces")
            
            # Rename old file to indicate migration complete
            backup_path = workspaces_file.with_suffix('.json.migrated')
            workspaces_file.rename(backup_path)
            logger.info(f"Renamed {workspaces_file} to {backup_path}")
            
        except Exception as e:
            logger.error(f"Failed to migrate workspaces: {e}")