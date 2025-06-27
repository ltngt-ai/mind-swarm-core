"""
Project detection and management for MindSwarm.

This module provides utilities for finding and managing MindSwarm projects.
A project is identified by a .mindswarm directory containing project configuration.
"""
import json
from pathlib import Path
from typing import Any, Optional, Dict

from mindswarm.core.exceptions import MindSwarmError
from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


class ProjectNotFoundError(MindSwarmError):
    """Raised when a MindSwarm project cannot be found."""
    pass


class ProjectError(MindSwarmError):
    """Base class for project-related errors."""
    pass


def find_project(start_path: Optional[Path] = None, marker: str = ".mindswarm") -> Path:
    """
    Search for a MindSwarm project by looking for a marker directory.
    
    Walks up the directory tree from start_path (or current directory) 
    looking for the marker directory.
    
    Args:
        start_path: Starting directory for search (default: current directory)
        marker: Name of the marker directory (default: .mindswarm)
        
    Returns:
        Path to the project root (parent of marker directory)
        
    Raises:
        ProjectNotFoundError: If no project is found
    """
    current = Path(start_path).resolve() if start_path else Path.cwd().resolve()
    visited = set()
    
    logger.debug(f"Searching for project from: {current}")
    
    while True:
        try:
            # Resolve symlinks
            real_current = current.resolve()
            
            # Prevent infinite loops
            if str(real_current) in visited:
                break
            visited.add(str(real_current))
            
            # Check for marker directory
            marker_path = real_current / marker
            if marker_path.is_dir():
                logger.info(f"Found workspace at: {real_current}")
                return real_current
                
        except PermissionError as e:
            logger.warning(f"Permission denied accessing {current}: {e}")
        except Exception as e:
            logger.debug(f"Error accessing {current}: {e}")
            
        # Move up to parent directory
        if current.parent == current:
            break
        current = current.parent
    
    raise ProjectNotFoundError(
        f"No {marker} directory found in {start_path or 'current directory'} or parent directories"
    )


def load_project_config(project_path: Path) -> Optional[Dict[str, Any]]:
    """
    Load project configuration from project directory.
    
    Args:
        project_path: Path to project root
        
    Returns:
        Project configuration dictionary or None if not found
        
    Raises:
        ProjectError: If configuration file is invalid
    """
    config_path = project_path / ".mindswarm" / "project.json"
    
    if not config_path.exists():
        logger.debug(f"No project configuration found at: {config_path}")
        return None
        
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
            logger.info(f"Loaded project configuration from: {config_path}")
            return config
    except json.JSONDecodeError as e:
        raise ProjectError(f"Invalid JSON in project configuration: {e}")
    except Exception as e:
        raise ProjectError(f"Error loading project configuration: {e}")


def create_project(path: Path, project_name: str, **config) -> Path:
    """
    Create a new MindSwarm project.
    
    Args:
        path: Directory to create project in
        project_name: Name of the project
        **config: Additional configuration options
        
    Returns:
        Path to the created project
        
    Raises:
        ProjectError: If project creation fails
    """
    project_path = Path(path).resolve()
    marker_path = project_path / ".mindswarm"
    
    try:
        # Create marker directory
        marker_path.mkdir(parents=True, exist_ok=True)
        
        # Create default project configuration
        config_data = {
            "name": project_name,
            "version": "1.0.0",
            "created": Path.cwd().resolve().as_posix(),
            **config
        }
        
        config_path = marker_path / "project.json"
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, indent=2)
            
        logger.info(f"Created project at: {project_path}")
        return project_path
        
    except Exception as e:
        raise ProjectError(f"Failed to create project: {e}")