"""
PathManager Service - Centralized path management for all Mind-Swarm components.

This service provides a unified interface for resolving paths across the system:
- System paths (core, runtime, storage)
- User workspace paths
- Subspace paths (system and user)
- Agent home directories
- Journal and log locations

This eliminates scattered path logic and hardcoded directory assumptions.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mind_swarm.core.logging import get_logger
from mind_swarm.core.settings import get_settings

logger = get_logger(__name__)


@dataclass
class UserWorkspace:
    """Information about a user's workspace."""

    user_id: str
    username: str
    base_path: Path
    subspaces_path: Path

    def __post_init__(self) -> None:
        """Ensure paths are Path objects."""
        self.base_path = Path(self.base_path)
        self.subspaces_path = Path(self.subspaces_path)


class PathManager:
    """Centralized path management service for Mind-Swarm.

    Provides unified access to all system and user paths:
    - System directories (core, runtime, storage)
    - User workspaces and subspaces
    - Agent home directories
    - Journal and log locations
    """

    def __init__(self, user_storage: Any | None = None) -> None:
        """Initialize the path manager.

        Args:
            user_storage: Optional user storage service for discovering user workspaces
        """
        self.settings = get_settings()
        self._user_workspaces: dict[str, UserWorkspace] = {}
        self.user_storage = user_storage

        # Subspace registry: subspace_name -> (path, user_id)
        # For system subspaces, user_id is "system"
        self._subspace_registry: dict[str, tuple[Path, str]] = {}

        # Core system paths
        self.system_subspaces_dir = Path(self.settings.subspaces_dir).expanduser()
        self.system_data_dir = Path(self.settings.data_dir).expanduser()
        self.storage_dir = self.system_data_dir / "storage"

        # Runtime paths
        self.runtime_paths = [Path(p) for p in self.settings.runtime_paths]

        logger.info(
            f"PathManager initialized - system subspaces: {self.system_subspaces_dir}"
        )

    # === User Workspace Management ===

    def register_user_workspace(
        self, user_id: str, username: str, base_path: Path | None = None
    ) -> UserWorkspace:
        """Register a user workspace and return its configuration.

        Args:
            user_id: Unique user identifier
            username: User's login name
            base_path: Optional custom base path, otherwise determined from username

        Returns:
            UserWorkspace configuration
        """
        if base_path is None:
            base_path = self._determine_user_base_path(username)

        workspace = UserWorkspace(
            user_id=user_id,
            username=username,
            base_path=base_path,
            subspaces_path=base_path / "subspaces",
        )

        self._user_workspaces[user_id] = workspace

        # Ensure workspace directories exist
        workspace.base_path.mkdir(parents=True, exist_ok=True)
        workspace.subspaces_path.mkdir(parents=True, exist_ok=True)

        logger.debug(f"Registered user workspace: {username} -> {workspace.base_path}")
        return workspace

    def get_user_workspace(self, user_id: str) -> UserWorkspace | None:
        """Get user workspace by ID."""
        return self._user_workspaces.get(user_id)

    def get_all_user_workspaces(self) -> list[UserWorkspace]:
        """Get all registered user workspaces."""
        return list(self._user_workspaces.values())

    def _determine_user_base_path(self, username: str) -> Path:
        """Determine the base path for a user's workspace."""
        # Extract username part before @ for directory naming
        clean_username = username.split("@")[0]

        # Use consistent naming pattern
        return Path.home() / f"mind-swarm-{clean_username}"

    def get_user_base_directory(self, user: Any) -> Path:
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

    def scan_and_register_all_users(self) -> list[UserWorkspace]:
        """Scan all users from storage and register their workspaces.

        This is the proper way to discover user workspaces, using the user storage
        to find all users and their configured base directories.

        Returns:
            List of registered user workspaces
        """
        if not self.user_storage:
            logger.warning("No user storage available for scanning users")
            return []

        try:
            registered = []

            # Get all users from storage
            users = self.user_storage.list_all_users()
            logger.info(
                f"Scanning {len(users)} users from storage for workspace registration"
            )

            for user in users:
                try:
                    # Get the user's configured base directory (respects custom settings)
                    base_dir = self.get_user_base_directory(user)

                    # Check if the user has a subspaces directory (indicates active workspace)
                    subspaces_dir = base_dir / "subspaces"
                    if subspaces_dir.exists():
                        # Register the workspace if not already registered
                        if user.user_id not in self._user_workspaces:
                            workspace = self.register_user_workspace(
                                user_id=user.user_id,
                                username=user.username,
                                base_path=base_dir,
                            )
                            registered.append(workspace)
                            logger.debug(
                                f"Registered user workspace from storage: {user.username} -> {base_dir}"
                            )
                        else:
                            logger.debug(
                                f"User workspace already registered: {user.username}"
                            )
                    else:
                        logger.debug(
                            f"User {user.username} has no subspaces directory at {subspaces_dir}"
                        )

                except Exception as e:
                    logger.warning(
                        f"Failed to register workspace for user {user.username}: {e}"
                    )

            logger.info(f"Registered {len(registered)} user workspaces from storage")
            return registered

        except Exception as e:
            logger.error(f"Failed to scan users from storage: {e}")
            return []

    # === Subspace Registry Management ===

    def _populate_subspace_registry(self) -> None:
        """Populate the subspace registry by scanning all workspaces.

        This should be called during server startup after all users are registered.
        """
        logger.debug("Populating subspace registry...")
        self._subspace_registry.clear()

        # Add system subspaces
        if self.system_subspaces_dir.exists():
            for subspace_dir in self.system_subspaces_dir.iterdir():
                if subspace_dir.is_dir():
                    self._subspace_registry[subspace_dir.name] = (
                        subspace_dir,
                        "system",
                    )
                    logger.debug(f"Registered system subspace: {subspace_dir.name}")

        # Add user subspaces
        for workspace in self._user_workspaces.values():
            if workspace.subspaces_path.exists():
                for subspace_dir in workspace.subspaces_path.iterdir():
                    if subspace_dir.is_dir():
                        if subspace_dir.name in self._subspace_registry:
                            existing_path, existing_user = self._subspace_registry[
                                subspace_dir.name
                            ]
                            logger.error(
                                f"SECURITY: Duplicate subspace name detected! "
                                f"Name: {subspace_dir.name}, "
                                f"Existing: {existing_path} (user: {existing_user}), "
                                f"Attempted: {subspace_dir} (user: {workspace.username}). "
                                f"Skipping registration to prevent hijacking."
                            )
                            continue
                        self._subspace_registry[subspace_dir.name] = (
                            subspace_dir,
                            workspace.user_id,
                        )
                        logger.debug(
                            f"Registered user subspace: {subspace_dir.name} "
                            f"(user: {workspace.username})"
                        )

        logger.debug(
            f"Subspace registry populated with {len(self._subspace_registry)} subspaces"
        )

    def register_subspace(
        self, subspace_name: str, subspace_path: Path, user_id: str
    ) -> None:
        """Register a new subspace in the registry.

        Args:
            subspace_name: Name of the subspace
            subspace_path: Path to the subspace directory
            user_id: User ID that owns the subspace ("system" for system subspaces)
        """
        if subspace_name in self._subspace_registry:
            existing_path, existing_user = self._subspace_registry[subspace_name]
            # Only allow updates from the same user
            if existing_user != user_id:
                raise ValueError(
                    f"Cannot register subspace '{subspace_name}': "
                    f"already owned by user {existing_user}"
                )
            logger.info(f"Updating subspace {subspace_name} registration")

        self._subspace_registry[subspace_name] = (subspace_path, user_id)
        logger.debug(
            f"Registered subspace: {subspace_name} -> {subspace_path} (user: {user_id})"
        )

    def unregister_subspace(self, subspace_name: str) -> None:
        """Remove a subspace from the registry.

        Args:
            subspace_name: Name of the subspace to remove
        """
        if subspace_name in self._subspace_registry:
            del self._subspace_registry[subspace_name]
            logger.debug(f"Unregistered subspace: {subspace_name}")

    def refresh_subspace_registry(self) -> None:
        """Refresh the subspace registry by rescanning all workspaces."""
        self._populate_subspace_registry()

    # === Subspace Path Resolution ===

    def find_subspace_by_name(self, subspace_name: str) -> Path | None:
        """Find a subspace by name alone using the registry.

        Since subspace names are unique across the system (they're subdomains),
        we can quickly look them up in the registry.

        Args:
            subspace_name: Name of the subspace to find

        Returns:
            Path to the subspace directory, or None if not found
        """
        if subspace_name in self._subspace_registry:
            path, user_id = self._subspace_registry[subspace_name]
            logger.debug(
                f"Found subspace in registry: {subspace_name} (user: {user_id})"
            )
            return path

        logger.warning(f"Subspace not found in registry: {subspace_name}")
        return None

    def get_subspace_path(self, subspace_name: str) -> Path:
        """Get the path to a specific subspace using the registry.

        Args:
            subspace_name: Name of the subspace

        Returns:
            Path to the subspace directory
        """
        # Look up subspace in registry
        if subspace_name not in self._subspace_registry:
            raise ValueError(f"Subspace '{subspace_name}' not found in registry")

        subspace_path, user_id = self._subspace_registry[subspace_name]
        return subspace_path

    def get_user_subspaces_path(self, user_id: str) -> Path:
        """Get the path to a user's subspaces directory.

        Args:
            user_id: User ID

        Returns:
            Path to the user's subspaces directory
        """
        workspace = self.get_user_workspace(user_id)
        if workspace:
            return workspace.subspaces_path
        # Fallback to standard user path if workspace not set up
        return self.get_user_storage_path(user_id) / "subspaces"

    def get_system_subspaces_path(self) -> Path:
        """Get the path to the system subspaces directory.

        Returns:
            Path to the system subspaces directory
        """
        return self.system_subspaces_dir

    def get_agent_home_path(self, subspace_name: str, agent_id: str) -> Path:
        """Get the home directory path for an agent using the registry.

        Args:
            subspace_name: Name of the subspace
            agent_id: Agent identifier

        Returns:
            Path to the agent's home directory
        """
        subspace_path = self.get_subspace_path(subspace_name)
        return subspace_path / "home" / agent_id

    def get_agent_journal_path(self, subspace_name: str, agent_id: str) -> Path:
        """Get the journal directory path for an agent using the registry.

        Args:
            subspace_name: Name of the subspace
            agent_id: Agent identifier

        Returns:
            Path to the agent's journal directory
        """
        agent_home = self.get_agent_home_path(subspace_name, agent_id)
        return agent_home / "journals"

    def get_agent_logs_path(self, subspace_name: str, agent_id: str) -> Path:
        """Get the logs directory path for an agent using the registry.

        Args:
            subspace_name: Name of the subspace
            agent_id: Agent identifier

        Returns:
            Path to the agent's logs directory
        """
        agent_home = self.get_agent_home_path(subspace_name, agent_id)
        return agent_home / "logs"

    def get_agent_memory_path(self, subspace_name: str, agent_id: str) -> Path:
        """Get the memory directory path for an agent using the registry.

        Args:
            subspace_name: Name of the subspace
            agent_id: Agent identifier

        Returns:
            Path to the agent's memory directory
        """
        agent_home = self.get_agent_home_path(subspace_name, agent_id)
        return agent_home / "memory"

    def get_agent_config_file(self, subspace_name: str, agent_id: str) -> Path:
        """Get the config file path for an agent using the registry.

        Args:
            subspace_name: Name of the subspace
            agent_id: Agent identifier

        Returns:
            Path to the agent's config.json file
        """
        agent_home = self.get_agent_home_path(subspace_name, agent_id)
        return agent_home / "config.json"

    def get_agent_state_file(self, subspace_name: str, agent_id: str) -> Path:
        """Get the state file path for an agent using the registry.

        Args:
            subspace_name: Name of the subspace
            agent_id: Agent identifier

        Returns:
            Path to the agent's state.json file
        """
        agent_home = self.get_agent_home_path(subspace_name, agent_id)
        return agent_home / "state.json"

    # === Agent Discovery ===

    def discover_all_agents(self) -> list[tuple[str, str, str | None, Path]]:
        """Discover all agents across system and user subspaces.

        Returns:
            List of tuples: (subspace_name, agent_id, user_id_or_none, state_file_path)
        """
        agents = []

        # Ensure all users from storage are registered first
        if self.user_storage:
            self.scan_and_register_all_users()

        # Discover system agents
        if self.system_subspaces_dir.exists():
            agents.extend(
                self._discover_agents_in_directory(self.system_subspaces_dir, None)
            )

        # Discover user agents from registered workspaces only
        for workspace in self._user_workspaces.values():
            if workspace.subspaces_path.exists():
                agents.extend(
                    self._discover_agents_in_directory(
                        workspace.subspaces_path, workspace.user_id
                    )
                )

        logger.info(f"Discovered {len(agents)} agents across all subspaces")
        return agents

    def _discover_agents_in_directory(
        self, subspaces_dir: Path, user_id: str | None
    ) -> list[tuple[str, str, str | None, Path]]:
        """Discover agents in a specific subspaces directory.

        Args:
            subspaces_dir: Directory containing subspaces
            user_id: User ID if this is a user directory, None for system

        Returns:
            List of tuples: (subspace_name, agent_id, user_id_or_none, state_file_path)
        """
        agents = []

        logger.debug(f"Scanning for agents in directory: {subspaces_dir}")

        # Look for agent state files (M-brain uses state.json)
        state_files = list(subspaces_dir.rglob("state.json"))
        logger.debug(f"Found {len(state_files)} state.json files in {subspaces_dir}")

        for state_file in state_files:
            logger.debug(f"Processing state file: {state_file}")
            try:
                # Extract subspace and agent ID from path
                # Path format: .../subspaces/{subspace_name}/home/{agent_id}/state.json
                parts = state_file.parts

                if "subspaces" in parts and "home" in parts:
                    subspace_idx = parts.index("subspaces")

                    # Find "home" AFTER "subspaces", not the first occurrence
                    home_idx = None
                    for i in range(subspace_idx + 1, len(parts)):
                        if parts[i] == "home":
                            home_idx = i
                            break

                    if (
                        home_idx is not None and home_idx == subspace_idx + 2
                    ):  # Correct structure
                        subspace_name = parts[subspace_idx + 1]
                        agent_id = parts[home_idx + 1]
                        agents.append((subspace_name, agent_id, user_id, state_file))
                        logger.debug(
                            f"Found agent: {agent_id} in subspace {subspace_name}"
                        )
                    else:
                        logger.debug(f"Invalid path structure in {state_file}")
                else:
                    logger.debug(
                        f"Missing 'subspaces' or 'home' in path parts for {state_file}"
                    )

            except (ValueError, IndexError) as e:
                logger.warning(f"Failed to parse agent path {state_file}: {e}")

        logger.debug(f"Discovered {len(agents)} agents in {subspaces_dir}")
        return agents

    # === Journal Discovery ===

    def discover_all_journals(self) -> list[Path]:
        """Discover all journal files across system and user subspaces.

        Returns:
            List of journal file paths
        """
        journals: list[Path] = []

        # System journals
        if self.system_subspaces_dir.exists():
            journals.extend(self.system_subspaces_dir.rglob("*.journal"))

        # User journals from registered workspaces
        for workspace in self._user_workspaces.values():
            if workspace.subspaces_path.exists():
                journals.extend(workspace.subspaces_path.rglob("*.journal"))

        return journals

    # === Storage Paths ===

    def get_storage_path(self) -> Path:
        """Get the main storage directory path."""
        return self.storage_dir

    def get_user_storage_path(self, user_id: str) -> Path:
        """Get storage path for a specific user."""
        return self.storage_dir / "users" / user_id

    def get_system_logs_path(self) -> Path:
        """Get the system logs directory path."""
        return self.system_data_dir / "logs"

    def get_agent_logs_by_port_path(self, port: int) -> Path:
        """Get agent logs directory for a specific server port."""
        return self.get_system_logs_path() / f"agents_port{port}"

    def get_config_path(self) -> Path:
        """Get the system config directory path."""
        return self.system_data_dir / "config"

    def get_schemas_path(self) -> Path:
        """Get the schemas directory path."""
        return self.get_config_path() / "schemas"

    def get_schema_file(self, schema_name: str) -> Path:
        """Get path to a specific schema file."""
        return self.get_schemas_path() / f"{schema_name}.json"

    def get_system_fallback_journals_path(self) -> Path:
        """Get the system fallback journals directory (when agent home is not available)."""
        return self.system_data_dir / "journals"

    # === Runtime Paths ===

    def get_runtime_paths(self) -> list[Path]:
        """Get all configured runtime paths."""
        return self.runtime_paths.copy()

    def get_primary_runtime_path(self) -> Path:
        """Get the primary runtime path (first configured path)."""
        if not self.runtime_paths:
            raise ValueError("No runtime paths configured")
        return self.runtime_paths[0]

    def get_runtime_agents_path(self) -> Path:
        """Get path to runtime agent definitions."""
        return self.get_primary_runtime_path() / "agents"

    def get_runtime_agent_types_path(self) -> Path:
        """Get path to runtime agent type definitions."""
        return self.get_primary_runtime_path() / "agent_types"

    def get_runtime_tools_path(self) -> Path:
        """Get path to runtime tools directory."""
        return self.get_primary_runtime_path() / "mbrain_modules" / "tools"

    def get_runtime_knowledge_path(self) -> Path:
        """Get path to runtime knowledge packs."""
        return self.get_primary_runtime_path() / "knowledge"

    # Shorter aliases for common usage
    def get_knowledge_packs_path(self) -> Path:
        """Get path to runtime knowledge packs (alias)."""
        return self.get_runtime_knowledge_path()

    def get_agent_types_path(self) -> Path:
        """Get path to runtime agent type definitions (alias)."""
        return self.get_runtime_agent_types_path()

    def get_tools_path(self) -> Path:
        """Get path to runtime tools directory (alias)."""
        return self.get_runtime_tools_path()

    def get_mbrain_modules_path(self) -> Path:
        """Get path to runtime M-brain modules (alias)."""
        return self.get_primary_runtime_path() / "mbrain_modules"

    def get_runtime_modules_path(self) -> Path:
        """Get path to runtime M-brain modules."""
        return self.get_primary_runtime_path() / "mbrain_modules"

    def get_runtime_templates_path(self) -> Path:
        """Get path to runtime templates directory."""
        return self.get_primary_runtime_path() / "templates"

    # === Future Overlay System Support ===

    def resolve_with_overlays(
        self, relative_path: str, context: dict[str, Any] | None = None
    ) -> list[Path]:
        """Resolve a path with overlay priority for future overlay system.

        This method provides the foundation for the future overlay system where
        files can be overridden at different levels (local → user → system → runtime).

        Args:
            relative_path: Relative path to resolve (e.g., "knowledge/example.yaml")
            context: Optional context with subspace_name, user_id, agent_id

        Returns:
            List of paths in priority order (highest priority first)

        Future overlay priority:
        1. Local agent override (in agent home)
        2. Local subspace override (in subspace directory)
        3. User workspace override (in user's workspace)
        4. System override (in system data directory)
        5. Runtime default (in runtime directory)
        """
        paths = []

        if context:
            subspace_name = context.get("subspace_name")
            user_id = context.get("user_id")
            agent_id = context.get("agent_id")

            # 1. Agent-level override (highest priority)
            if agent_id and subspace_name:
                agent_home = self.get_agent_home_path(subspace_name, agent_id)
                paths.append(agent_home / relative_path)

            # 2. Subspace-level override
            if subspace_name:
                subspace_path = self.get_subspace_path(subspace_name)
                paths.append(subspace_path / relative_path)

            # 3. User workspace override
            if user_id:
                workspace = self.get_user_workspace(user_id)
                if workspace:
                    paths.append(workspace.base_path / relative_path)

        # 4. System override
        paths.append(self.system_data_dir / relative_path)

        # 5. Runtime default (lowest priority)
        paths.append(self.get_primary_runtime_path() / relative_path)

        return paths

    def find_first_existing_overlay(
        self, relative_path: str, context: dict[str, Any] | None = None
    ) -> Path | None:
        """Find the first existing file in the overlay hierarchy.

        Args:
            relative_path: Relative path to find
            context: Optional context for overlay resolution

        Returns:
            Path to the first existing file, or None if not found
        """
        for path in self.resolve_with_overlays(relative_path, context):
            if path.exists():
                return path
        return None

    def validate_runtime_structure(self) -> bool:
        """Validate that the runtime directory has the expected structure.

        Returns:
            True if structure is valid, False otherwise
        """
        try:
            primary_runtime = self.get_primary_runtime_path()

            required_dirs = [
                "agents",
                "agent_types",
                "mbrain_modules",
                "mbrain_modules/tools",
                "knowledge",
            ]

            missing_dirs = []
            for dir_name in required_dirs:
                dir_path = primary_runtime / dir_name
                if not dir_path.exists():
                    missing_dirs.append(str(dir_path))

            if missing_dirs:
                logger.warning(
                    f"Runtime structure validation failed. Missing directories: {missing_dirs}"
                )
                return False

            logger.debug(
                f"Runtime structure validated successfully at {primary_runtime}"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to validate runtime structure: {e}")
            return False

    # === Agent Helper Functions for Tools ===

    def get_subspace_info(self, subspace_name: str) -> dict[str, Any] | None:
        """Get information about a subspace from the registry.

        This replaces SubspaceService.get_subspace() for agent tools.

        Args:
            subspace_name: Name of the subspace

        Returns:
            Dict with subspace info or None if not found
        """
        if subspace_name not in self._subspace_registry:
            return None

        path, user_id = self._subspace_registry[subspace_name]

        # Build subspace info similar to what SubspaceService returned
        return {
            "name": subspace_name,
            "home_path": path / "home",
            "path": path,
            "user_id": user_id,
            "is_system": user_id == "system",
        }

    def list_agents_in_subspace(self, subspace_name: str) -> list[str]:
        """List all agents in a subspace by scanning the home directory.

        Args:
            subspace_name: Name of the subspace

        Returns:
            List of agent IDs found in the subspace
        """
        subspace_info = self.get_subspace_info(subspace_name)
        if not subspace_info:
            return []

        home_path = subspace_info["home_path"]
        if not home_path.exists():
            return []

        # Scan for agent directories
        agent_ids = []
        for item in home_path.iterdir():
            if item.is_dir() and not item.name.startswith("."):
                agent_ids.append(item.name)

        return sorted(agent_ids)

    def agent_exists_in_subspace(self, subspace_name: str, agent_id: str) -> bool:
        """Check if an agent exists in a subspace.

        Args:
            subspace_name: Name of the subspace
            agent_id: Agent ID to check

        Returns:
            True if agent directory exists, False otherwise
        """
        subspace_info = self.get_subspace_info(subspace_name)
        if not subspace_info:
            return False

        agent_path = subspace_info["home_path"] / agent_id
        return bool(agent_path.exists())


# Global path manager instance
_path_manager: PathManager | None = None


def get_path_manager() -> PathManager:
    """Get the global path manager instance."""
    global _path_manager
    if _path_manager is None:
        _path_manager = PathManager()
    return _path_manager


def initialize_path_manager(user_storage: Any) -> PathManager:
    """Initialize the global path manager with user storage access.

    This should be called during server startup to provide PathManager
    with access to user storage for proper workspace discovery.

    Args:
        user_storage: User storage service for discovering user workspaces

    Returns:
        The initialized PathManager instance
    """
    global _path_manager
    _path_manager = PathManager(user_storage=user_storage)

    # Scan and register all users and their workspaces
    _path_manager.scan_and_register_all_users()

    # Populate the subspace registry for fast lookups
    _path_manager._populate_subspace_registry()

    return _path_manager


def set_path_manager(manager: PathManager) -> None:
    """Set the global path manager instance (for testing)."""
    global _path_manager
    _path_manager = manager
