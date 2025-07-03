"""
Project detection and management for Mind-Swarm.

This module provides utilities for finding and managing Mind-Swarm projects.
A project is identified by a .mindswarm directory containing project configuration.
"""

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from mind_swarm.core.exceptions import Mind_SwarmError
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


async def migrate_legacy_config(
    legacy_config_path: Path, project_path: Path
) -> dict[str, Any]:
    """
    Migrate legacy project configuration to new storage system.

    Args:
        legacy_config_path: Path to legacy project.json file
        project_path: Path to project root directory

    Returns:
        Migrated configuration data as dictionary

    Raises:
        ProjectError: If migration fails
    """
    try:
        # Load legacy config
        with open(legacy_config_path, encoding="utf-8") as f:
            config_data = json.load(f)

        # Generate project ID for migration
        project_id = "".join(
            c for c in config_data.get("name", "unknown") if c.isalnum() or c in "-_"
        )
        config_data["id"] = project_id
        config_data["path"] = str(project_path)

        # Store in new storage system
        from mind_swarm.storage import (
            EnhancedJSONStorage,
            StorageKey,
            StorageScope,
            StorageService,
        )

        storage_service = StorageService(EnhancedJSONStorage(Path("data/storage")))
        config_model = ProjectConfig(**config_data)
        key = StorageKey(StorageScope.PROJECT, project_id, "config")
        await storage_service.backend.put(key, config_model, "system")

        # Remove legacy file after successful migration
        legacy_config_path.unlink()
        logger.info(f"Migrated project config to new storage system: {project_id}")

        result: dict[str, Any] = config_model.model_dump()
        return result

    except Exception as e:
        logger.error(f"Failed to migrate legacy config {legacy_config_path}: {e}")
        raise ProjectError(f"Legacy config migration failed: {e}") from e


async def store_project_config(config_data: dict[str, Any]) -> None:
    """
    Store project configuration in the new storage system.

    Args:
        config_data: Project configuration dictionary

    Raises:
        ProjectError: If storage fails
    """
    try:
        from mind_swarm.storage import (
            EnhancedJSONStorage,
            StorageKey,
            StorageScope,
            StorageService,
        )

        storage_service = StorageService(EnhancedJSONStorage(Path("data/storage")))
        config_model = ProjectConfig(**config_data)
        key = StorageKey(StorageScope.PROJECT, config_data["id"], "config")
        await storage_service.backend.put(key, config_model, "system")

    except Exception as e:
        logger.error(f"Failed to store project config: {e}")
        raise ProjectError(f"Project config storage failed: {e}") from e


class ProjectConfig(BaseModel):
    """Project configuration model."""

    id: str
    name: str
    version: str = "1.0.0"
    created: str
    path: str


class ProjectNotFoundError(Mind_SwarmError):
    """Raised when a Mind-Swarm project cannot be found."""

    pass


class ProjectError(Mind_SwarmError):
    """Base class for project-related errors."""

    pass


def find_project(start_path: Path | None = None, marker: str = ".mindswarm") -> Path:
    """
    Search for a Mind-Swarm project by looking for a marker directory.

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


async def load_project_config(project_path: Path) -> dict[str, Any] | None:
    """
    Load project configuration from new storage system.

    Args:
        project_path: Path to project root

    Returns:
        Project configuration dictionary or None if not found

    Raises:
        ProjectError: If configuration loading fails
    """
    try:
        # First check if legacy config exists and migrate it
        legacy_config_path = project_path / ".mindswarm" / "project.json"
        if legacy_config_path.exists():
            logger.info(f"Found legacy config, migrating: {legacy_config_path}")
            return await migrate_legacy_config(legacy_config_path, project_path)

        # Try to load from new storage system
        # For now, we'll need the project name/id to load from storage
        # This is a limitation - we'd need to scan all project configs or maintain an index
        logger.debug(f"No legacy config found at: {legacy_config_path}")
        return None

    except json.JSONDecodeError as e:
        raise ProjectError(f"Invalid JSON in project configuration: {e}") from e
    except Exception as e:
        raise ProjectError(f"Error loading project configuration: {e}") from e


async def create_project(path: Path, project_name: str, **config: Any) -> Path:
    """
    Create a new Mind-Swarm project.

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
        # Create marker directory (still needed for project detection)
        marker_path.mkdir(parents=True, exist_ok=True)

        # Generate project ID from name
        project_id = "".join(c for c in project_name if c.isalnum() or c in "-_")

        # Create default project configuration
        config_data = {
            "id": project_id,
            "name": project_name,
            "version": "1.0.0",
            "created": Path.cwd().resolve().as_posix(),
            "path": str(project_path),
            **config,
        }

        # Store configuration in new storage system instead of .mindswarm/project.json
        await store_project_config(config_data)

        logger.info(f"Created project at: {project_path} with ID: {project_id}")
        return project_path

    except Exception as e:
        raise ProjectError(f"Failed to create project: {e}") from e
