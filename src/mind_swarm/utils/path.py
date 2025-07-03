"""
Path management utilities for Mind-Swarm.

This module provides a singleton PathManager for managing project paths.
"""

import re
import unicodedata
from pathlib import Path
from typing import Any

from mind_swarm.core.exceptions import Mind_SwarmError

# Maximum length for directory names (leaving room for filesystem limits)
MAX_DIR_LENGTH = 200


def sanitize_directory_name(name: str) -> str:
    """
    Sanitize a string to be safe for use as a directory name.

    Converts potentially problematic characters to safe alternatives:
    - Spaces become hyphens
    - Special characters are removed or replaced
    - Unicode is normalized
    - Result is lowercase

    Args:
        name: The name to sanitize

    Returns:
        A sanitized directory name safe for filesystem use

    Examples:
        >>> sanitize_directory_name("My Project!")
        'my-project'
        >>> sanitize_directory_name("Test/Project<>Name")
        'test-project-name'
    """
    # Normalize unicode characters
    name = unicodedata.normalize("NFKD", name)

    # Convert to ASCII, ignoring non-ASCII chars
    name = name.encode("ascii", "ignore").decode("ascii")

    # Replace various separators and special characters with hyphens
    name = name.replace(" ", "-")
    name = name.replace("/", "-")
    name = name.replace("\\", "-")

    # Replace any sequence of special characters with a single hyphen
    # This handles <>, !, @, #, etc.
    name = re.sub(r"[^a-zA-Z0-9\-_.]+", "-", name)

    # Replace multiple hyphens with single hyphen
    name = re.sub(r"-+", "-", name)

    # Remove leading/trailing hyphens and dots
    name = name.strip("-.")

    # Convert to lowercase for consistency
    name = name.lower()

    # Ensure name is not empty
    if not name:
        name = "project"

    # Limit length to be filesystem friendly (255 chars is typical limit)
    if len(name) > MAX_DIR_LENGTH:
        name = name[:MAX_DIR_LENGTH]

    return name


class PathError(Mind_SwarmError):
    """Raised when there's an issue with path operations."""

    pass


class PathManager:
    """
    Path manager for managing project paths with worktree support.

    Each project gets its own PathManager instance to enforce
    file-level protection within that project's boundaries.
    Supports transparent worktree resolution based on context.
    """

    # Worktree base directory within projects
    WORKTREE_BASE = ".mindswarm/worktrees"

    def __init__(self, project_id: str, context: Any = None) -> None:
        """
        Initialize PathManager for a specific project.

        Args:
            project_id: Project ID this PathManager is associated with
            context: Optional UnifiedContext for worktree awareness
        """
        self._project_id = project_id
        self._context = context
        self._app_path: Path | None = None
        self._project_path: Path | None = None
        self._workspace_path: Path | None = None
        self._worktree_path: Path | None = None
        self._initialized = False

    @property
    def project_id(self) -> str:
        """Get the project ID this PathManager is associated with."""
        return self._project_id

    def initialize_with_project_json(self, project_json: dict[str, Any]) -> None:
        """
        Initialize PathManager using values from a project.json dict.

        Args:
            project_json: Dictionary containing project configuration
                Expected keys: path (project_path), workspace_path

        Raises:
            ValueError: If 'path' entry is missing from project_json
        """
        if self._initialized:
            return  # Already initialized, don't allow re-initialization
        project_path = project_json.get("path")
        if not project_path:
            raise ValueError("project.json must contain a 'path' entry")
        self._project_path = Path(str(project_path)).resolve()

        workspace_path = project_json.get("workspace_path")
        self._workspace_path = (
            Path(str(workspace_path)).resolve()
            if workspace_path
            else self._project_path
        )

        # app_path should be the Mind-Swarm project root
        # __file__ is path.py, go up: utils -> mindswarm -> src -> project root
        self._app_path = Path(__file__).parent.parent.parent.parent.resolve()
        self._initialized = True

    def initialize(
        self,
        config_values: dict[str, Any] | None = None,
        cli_args: dict[str, Any] | None = None,
    ) -> None:
        """
        Initialize PathManager with configuration values.

        Args:
            config_values: Configuration dictionary with path settings
            cli_args: CLI arguments that override config values
        """
        if self._initialized:
            return  # Already initialized, don't allow re-initialization
        config_values = config_values or {}
        cli_args = cli_args or {}

        # Apply config values
        if config_values.get("project_path") is not None:
            self._project_path = Path(config_values["project_path"])
        if config_values.get("workspace_path") is not None:
            self._workspace_path = Path(config_values["workspace_path"])

        # CLI args override config
        if cli_args.get("project_path") is not None:
            self._project_path = Path(cli_args["project_path"])
        if cli_args.get("workspace_path") is not None:
            self._workspace_path = Path(cli_args["workspace_path"])

        # Set defaults
        if self._project_path is None:
            self._project_path = Path.cwd()
        if self._workspace_path is None:
            self._workspace_path = self._project_path

        # Resolve all paths
        self._project_path = self._project_path.resolve()
        self._workspace_path = self._workspace_path.resolve()
        # app_path should be the Mind-Swarm project root
        # __file__ is path.py, go up: utils -> mindswarm -> src -> project root
        self._app_path = Path(__file__).parent.parent.parent.parent.resolve()
        self._initialized = True

    @property
    def app_path(self) -> Path:
        """Get the application root path."""
        if not self._initialized:
            raise PathError("PathManager not initialized")
        assert self._app_path is not None
        return self._app_path

    @property
    def project_path(self) -> Path:
        """Get the project path (base project, not worktree)."""
        if not self._initialized:
            raise PathError("PathManager not initialized")
        assert self._project_path is not None
        return self._project_path

    @property
    def effective_root(self) -> Path:
        """Get the effective root directory (project or worktree)."""
        if not self._initialized:
            raise PathError("PathManager not initialized")

        # Check if we have a worktree context
        if self._context and hasattr(self._context, "metadata"):
            worktree_name = self._context.metadata.get("worktree_name")
            if worktree_name and isinstance(worktree_name, str):
                assert self._project_path is not None
                worktree_path: Path = (
                    self._project_path / self.WORKTREE_BASE / worktree_name
                )
                if worktree_path.exists():
                    return worktree_path

        # Default to project path
        assert self._project_path is not None
        return self._project_path

    @property
    def workspace_path(self) -> Path:
        """Get the workspace path."""
        if not self._initialized:
            raise PathError("PathManager not initialized")
        assert self._workspace_path is not None
        return self._workspace_path

    def resolve_path(self, template_string: str) -> str:
        """
        Resolve path templates in a string.

        Args:
            template_string: String containing path templates like {project_path}

        Returns:
            String with templates replaced by actual paths

        Raises:
            PathError: If PathManager not initialized
        """
        if not self._initialized:
            raise PathError("PathManager not initialized")

        resolved = template_string
        resolved = resolved.replace("{app_path}", str(self._app_path))
        resolved = resolved.replace("{project_path}", str(self._project_path))
        resolved = resolved.replace("{workspace_path}", str(self._workspace_path))
        return resolved

    def resolve_relative(self, relative_path: str) -> Path:
        """
        Resolve a relative path to absolute within the effective root.

        Args:
            relative_path: Path relative to project root (e.g., "src/main.py")

        Returns:
            Absolute path within project or worktree

        Raises:
            ValueError: If path is absolute
            PathError: If path escapes boundaries
        """
        if not self._initialized:
            raise PathError("PathManager not initialized")

        path_obj = Path(relative_path)

        # Reject absolute paths
        if path_obj.is_absolute():
            raise ValueError(
                f"Absolute paths are not allowed. Use relative path instead: {relative_path}"
            )

        # Resolve within effective root
        resolved = (self.effective_root / path_obj).resolve()

        # Security check - must stay within boundaries after resolution
        try:
            resolved.relative_to(self.effective_root.resolve())
        except ValueError as e:
            raise PathError(f"Path escapes project boundaries: {relative_path}") from e

        return resolved

    def is_path_within_workspace(self, path: Path | str) -> bool:
        """
        Check if a path is within the workspace directory.
        Supports both absolute paths (for compatibility) and relative paths.

        Args:
            path: Path to check

        Returns:
            True if path is within workspace, False otherwise
        """
        if not self._initialized:
            raise PathError("PathManager not initialized")
        try:
            path_obj = Path(path)

            if path_obj.is_absolute():
                # Handle absolute path
                resolved_path = path_obj.resolve()
                # Check against both project path and effective root
                project_path = self._project_path
                if project_path is None:
                    return False
                return resolved_path.is_relative_to(
                    project_path
                ) or resolved_path.is_relative_to(self.effective_root)
            else:
                # Handle relative path
                try:
                    self.resolve_relative(str(path))
                    return True
                except (ValueError, PathError):
                    return False
        except Exception:
            return False

    def is_path_allowed(self, path: Path | str) -> bool:
        """
        Check if path is allowed for file operations.

        A path is allowed if it's within the workspace directory.

        Args:
            path: Path to check

        Returns:
            True if path is allowed, False otherwise
        """
        return self.is_path_within_workspace(path)

    def to_relative(self, absolute_path: Path | str) -> str:
        """
        Convert an absolute path to relative path from effective root.

        Args:
            absolute_path: Absolute path to convert

        Returns:
            Relative path string

        Raises:
            ValueError: If path is outside project
        """
        if not self._initialized:
            raise PathError("PathManager not initialized")

        path_obj = Path(absolute_path)

        # Try to make relative to effective root first
        try:
            return str(path_obj.relative_to(self.effective_root))
        except ValueError:
            # Try project path if not in effective root
            try:
                project_path = self._project_path
                if project_path is None:
                    raise ValueError(
                        f"PathManager project path not set: {absolute_path}"
                    )
                return str(path_obj.relative_to(project_path))
            except ValueError as e:
                raise ValueError(f"Path is outside project: {absolute_path}") from e

    def set_worktree_context(self, worktree_name: str) -> None:
        """
        Set the worktree context for this PathManager.

        Args:
            worktree_name: Name of the worktree to use
        """
        if not self._initialized:
            raise PathError("PathManager not initialized")
        if self._project_path is None:
            raise PathError("PathManager project path not set")

        worktree_path = self._project_path / self.WORKTREE_BASE / worktree_name
        if not worktree_path.exists():
            raise PathError(f"Worktree does not exist: {worktree_name}")

        self._worktree_path = worktree_path

        # Update context metadata if available
        if self._context and hasattr(self._context, "metadata"):
            self._context.metadata["worktree_name"] = worktree_name
