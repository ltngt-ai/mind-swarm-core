"""Filesystem utilities for tools."""

from pathlib import Path
from typing import Any, Optional

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


def get_project_path(context: Any) -> Optional[str]:
    """Extract project path from tool context.
    
    Args:
        context: Tool execution context
        
    Returns:
        Project path as string, or None if not available
    """
    if not context:
        return None
        
    # Try to get from agent's project context
    if hasattr(context, "agent") and hasattr(context.agent, "project_path"):
        return str(context.agent.project_path)
    
    # Try to get from project service
    if hasattr(context, "project_service"):
        project = context.project_service.get_current_project()
        if project and hasattr(project, "path"):
            return str(project.path)
    
    # Try to get from context metadata
    if hasattr(context, "metadata") and isinstance(context.metadata, dict):
        if "project_path" in context.metadata:
            return str(context.metadata["project_path"])
            
    # Try current working directory as last resort
    try:
        cwd = Path.cwd()
        # Check if it looks like a project (has .mind_swarm directory)
        if (cwd / ".mind_swarm").exists():
            return str(cwd)
    except Exception as e:
        logger.debug(f"Could not get current working directory: {e}")
    
    return None


def resolve_path(path: str, base_path: Optional[str] = None) -> Path:
    """Resolve a path, optionally relative to a base path.
    
    Args:
        path: Path to resolve
        base_path: Optional base path for relative resolution
        
    Returns:
        Resolved Path object
    """
    p = Path(path)
    
    # If absolute, return as is
    if p.is_absolute():
        return p
        
    # If base path provided, resolve relative to it
    if base_path:
        return (Path(base_path) / p).resolve()
        
    # Otherwise resolve relative to current directory
    return p.resolve()


def ensure_safe_path(path: Path, base_path: Path) -> Path:
    """Ensure a path is within the allowed base path.
    
    Args:
        path: Path to check
        base_path: Base path that must contain the target path
        
    Returns:
        The path if safe
        
    Raises:
        ValueError: If path is outside base_path
    """
    try:
        # Resolve both paths to absolute
        resolved_path = path.resolve()
        resolved_base = base_path.resolve()
        
        # Check if path is within base
        resolved_path.relative_to(resolved_base)
        return resolved_path
        
    except ValueError:
        raise ValueError(f"Path '{path}' is outside allowed base path '{base_path}'")