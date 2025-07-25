"""
Subspace service for managing Mind-Swarm subspaces.

Handles creation, management, and filesystem operations for subspaces.
Each subspace is a sandboxed directory structure where agents live and work.
"""

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from mind_swarm.core.exceptions import Mind_SwarmError
from mind_swarm.core.logging import get_logger
from mind_swarm.schemas.subspace import (
    Subspace,
    SubspaceCreate,
    SubspaceInfo,
    SubspaceUpdate,
)

logger = get_logger(__name__)


class SubspaceError(Mind_SwarmError):
    """Subspace-specific errors."""

    pass


class NotFoundError(SubspaceError):
    """Subspace not found error."""

    pass


class ValidationError(SubspaceError):
    """Validation error."""

    pass


# Simple identifier validation
def validate_identifier(name: str) -> bool:
    """Validate identifier name."""
    import re

    return bool(re.match(r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$", name))


class SubspaceService:
    """Service for managing Mind-Swarm subspaces."""

    def __init__(
        self,
        storage: Any,
        base_path: Path,
        agent_manager: Any | None = None,
        user_id: str | None = None,
        requester: str | None = None,
    ):
        """
        Initialize the subspace service.

        Args:
            storage: Storage backend for subspace metadata
            base_path: Base directory where all subspaces will be created
            agent_manager: Optional agent manager for creating mayor agents
            user_id: Optional user ID for user-specific subspace management
            requester: Optional requester identity for storage permissions (defaults to user_id)
        """
        self.storage = storage
        self.base_path = Path(base_path).resolve()
        self.agent_manager = agent_manager
        self.user_id = user_id  # Store user_id for user-specific operations
        self.requester = requester or user_id  # Who's making the storage requests
        self._ensure_base_directory()

    def _ensure_base_directory(self) -> None:
        """Ensure the base directory for subspaces exists."""
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _get_subspace_path(self, subspace_name: str) -> Path:
        """Get the filesystem path for a subspace."""
        from mind_swarm.services.path_manager import get_path_manager

        path_manager = get_path_manager()

        # If we have a user_id, create in user's subspace directory
        if self.user_id:
            return path_manager.get_user_subspaces_path(self.user_id) / subspace_name
        else:
            # ONLY allow system subspace creation without user_id
            # This is a CRITICAL security check - no fallbacks!
            if subspace_name != "system":
                raise RuntimeError(
                    f"SECURITY VIOLATION: Attempted to create non-system subspace '{subspace_name}' "
                    f"without user_id. This is not allowed. Only the 'system' subspace can be "
                    f"created in the system path."
                )
            return path_manager.get_system_subspaces_path() / subspace_name

    def _create_subspace_structure(self, subspace_path: Path) -> tuple[Path, Path]:
        """
        Create the standard subspace directory structure.

        Returns:
            Tuple of (work_path, home_path)
        """
        # Create main directories
        work_path = subspace_path / "work"
        home_path = subspace_path / "home"

        work_path.mkdir(parents=True, exist_ok=True)
        home_path.mkdir(parents=True, exist_ok=True)

        # Create a README in the subspace root
        readme_path = subspace_path / "README.md"
        readme_content = """# Mind-Swarm Subspace

This is a Mind-Swarm subspace directory. Do not modify the structure manually.

## Directory Structure
- `work/` - Git repositories and work files
- `home/` - Agent home directories
- `subspace.json` - Subspace metadata (do not edit)
"""
        readme_path.write_text(readme_content)

        return work_path, home_path

    def _scan_agents_in_home(self, home_path: Path) -> tuple[list[str], str]:
        """
        Scan the home directory for agents and detect the mayor.

        Args:
            home_path: Path to the subspace home directory

        Returns:
            Tuple of (agent_ids, mayor_agent_id)
        """
        agent_ids = []
        mayor_agent_id = ""

        if home_path.exists():
            for agent_dir in home_path.iterdir():
                if agent_dir.is_dir():
                    agent_ids.append(agent_dir.name)
                    if agent_dir.name == "mayor":
                        mayor_agent_id = "mayor"

        return agent_ids, mayor_agent_id

    def _create_agent_home_structure(self, agent_home: Path) -> None:
        """
        Create the full agent home directory structure for M-Brain persistence.

        Args:
            agent_home: Path to the agent's home directory
        """
        # Create main agent home directory
        agent_home.mkdir(parents=True, exist_ok=True)

        # Create subdirectories for M-Brain persistence
        memory_dir = agent_home / "memory"
        logs_dir = agent_home / "logs"
        journals_dir = agent_home / "journals"

        memory_dir.mkdir(exist_ok=True)
        logs_dir.mkdir(exist_ok=True)
        journals_dir.mkdir(exist_ok=True)

        # Create initial config file if it doesn't exist
        config_file = agent_home / "config.json"
        if not config_file.exists():
            initial_config = {
                "created_at": datetime.utcnow().isoformat(),
                "agent_type": "mbrain",
                "version": "1.0",
                "directories": {
                    "memory": str(memory_dir),
                    "logs": str(logs_dir),
                    "journals": str(journals_dir),
                },
            }
            config_file.write_text(json.dumps(initial_config, indent=2))

        # Create README for agent home
        readme_file = agent_home / "README.md"
        if not readme_file.exists():
            readme_content = """# M-Brain Agent Home Directory

This directory contains all persistent data for this M-Brain agent.

## Directory Structure
- `memory/` - Agent memory storage (hierarchical memory, ROM, working memory)
- `logs/` - Agent-specific logs (narrative, debug logs)
- `journals/` - Agent journals and state history
- `state.json` - Current agent state for sleep/wake cycles (created when needed)
- `config.json` - Agent configuration and metadata

## Important
Do not manually edit files in this directory unless you know what you're doing.
The agent manages its own persistent state.
"""
            readme_file.write_text(readme_content)

        logger.debug(f"Created agent home structure at {agent_home}")

    async def create_subspace(
        self, create_model: SubspaceCreate, creator_agent_id: str | None = None
    ) -> Subspace:
        """
        Create a new subspace.

        Args:
            create_model: Subspace creation model
            creator_agent_id: ID of the agent creating the subspace

        Returns:
            Created subspace

        Raises:
            ValidationError: If the subspace name is invalid or already exists
            SubspaceError: If creation fails
        """
        # Validate the subspace name
        if not validate_identifier(create_model.name):
            raise ValidationError(f"Invalid subspace name: {create_model.name}")

        # Check if subspace already exists
        from mind_swarm.storage.core import StorageKey, StorageScope

        # Use user-specific storage key if user_id is provided
        if self.user_id:
            storage_key = StorageKey(
                StorageScope.USER, f"users/{self.user_id}/subspaces", create_model.name
            )
            requester = self.requester
        else:
            storage_key = StorageKey(
                StorageScope.SYSTEM, "subspaces", create_model.name
            )
            requester = self.requester or "system"

        existing = await self.storage.get(storage_key, dict, requester)
        if existing:
            raise ValidationError(f"Subspace '{create_model.name}' already exists")

        # Create filesystem structure
        subspace_path = self._get_subspace_path(create_model.name)
        if subspace_path.exists():
            raise SubspaceError(f"Subspace directory already exists: {subspace_path}")

        try:
            subspace_path.mkdir(parents=True)
            work_path, home_path = self._create_subspace_structure(subspace_path)

            # Create the subspace object
            now = datetime.utcnow()
            subspace = Subspace(
                name=create_model.name,
                owner_id=create_model.owner_id,
                display_name=create_model.display_name,
                description=create_model.description,
                base_path=subspace_path,
                work_path=work_path,
                home_path=home_path,
                created_at=now,
                updated_at=now,
                mayor_agent_id="",  # Will be set when mayor is created
                agent_ids=[],
                is_sandboxed=False,  # TODO: Implement sandboxing
            )

            # Save subspace metadata to storage first
            from mind_swarm.storage.core import StorageKey, StorageScope

            # Use user-specific storage key if user_id is provided
            if self.user_id:
                storage_key = StorageKey(
                    StorageScope.USER, f"users/{self.user_id}/subspaces", subspace.name
                )
                requester = self.requester
            else:
                storage_key = StorageKey(
                    StorageScope.SYSTEM, "subspaces", subspace.name
                )
                requester = self.requester or "system"

            await self.storage.put(storage_key, subspace, requester)

            # Create mayor agent if agent_manager is available
            logger.info(
                f"[MAYOR-CREATE] Checking agent_manager: {self.agent_manager is not None}"
            )
            if self.agent_manager:
                logger.info(
                    f"[MAYOR-CREATE] Creating mayor agent for subspace {create_model.name}"
                )
                try:
                    # Generate mayor agent ID (just "mayor" - subspace is the domain)
                    mayor_id = "mayor"

                    # Template variables for the mayor
                    template_vars = {
                        "display_name": f"Mayor of {create_model.display_name or create_model.name}",
                        "subspace_name": create_model.name,
                        "role": "subspace_mayor",
                        "description": f"I am the mayor of {create_model.name} subspace, responsible for welcoming agents and managing the community.",
                    }

                    logger.info(
                        "[MAYOR-CREATE] Calling agent_manager.create_mbrain_in_subspace with mbrain_type='mayor'"
                    )
                    # Create the mayor agent using the agent manager
                    # Pass self so the mayor is created with the correct user context
                    await self.agent_manager.create_mbrain_in_subspace(
                        subspace_name=create_model.name,
                        agent_id=mayor_id,
                        mbrain_type="mayor",
                        template_vars=template_vars,
                        subspace_service=self,
                    )
                    logger.info(
                        f"[MAYOR-CREATE] Mayor agent created successfully for {create_model.name}"
                    )

                    # Add mayor to subspace using the proper method
                    # This will handle setting mayor_agent_id, adding to agent_ids,
                    # creating home directory, and updating storage
                    await self.add_agent_to_subspace(
                        subspace_name=subspace.name,
                        agent_id=mayor_id,  # Just "mayor", not FQN
                        is_mayor=True,
                    )

                    # Create residents mailing list for the subspace
                    try:
                        from mind_swarm.services.mailing_list_service import (
                            MailingListService,
                        )
                        from mind_swarm.services.service_registry import (
                            get_service_registry,
                        )

                        mailing_list_service = get_service_registry().get(
                            MailingListService
                        )
                        if mailing_list_service:
                            list_address = (
                                await mailing_list_service.create_residents_list(
                                    subspace_name=subspace.name,
                                    initial_members=[
                                        mayor_id
                                    ],  # Start with just the mayor
                                )
                            )
                            logger.info(
                                f"Created residents mailing list: {list_address}"
                            )
                    except Exception as e:
                        logger.warning(
                            f"Could not create mailing list for subspace: {e}"
                        )

                    logger.info(
                        f"Created mayor agent '{mayor_id}' for subspace '{subspace.name}'",
                        extra={
                            "subspace_name": subspace.name,
                            "mayor_agent_id": mayor_id,
                        },
                    )

                except Exception as e:
                    logger.error(
                        f"[MAYOR-CREATE] Failed to create mayor for subspace '{subspace.name}': {e}",
                        extra={"subspace_name": subspace.name, "error": str(e)},
                    )
                    import traceback

                    logger.error(f"[MAYOR-CREATE] Traceback: {traceback.format_exc()}")
                    # Continue without mayor - subspace is still created

            # Also save metadata to filesystem for reference
            metadata_path = subspace_path / "subspace.json"
            metadata_path.write_text(json.dumps(subspace.dict(), indent=2, default=str))

            logger.info(
                f"Created subspace '{subspace.name}' at {subspace_path}",
                extra={
                    "subspace_name": subspace.name,
                    "owner_id": subspace.owner_id,
                    "creator_agent_id": creator_agent_id,
                    "mayor_agent_id": subspace.mayor_agent_id,
                },
            )

            # Register the new subspace in PathManager's registry for fast lookups
            from mind_swarm.services.path_manager import get_path_manager

            path_manager = get_path_manager()
            path_manager.register_subspace(
                subspace_name=subspace.name,
                subspace_path=subspace_path,
                user_id=self.user_id or "system",
            )

            return subspace

        except Exception as e:
            # Clean up on failure
            if subspace_path.exists():
                shutil.rmtree(subspace_path)
            raise SubspaceError(f"Failed to create subspace: {e}") from e

    async def get_subspace(self, subspace_name: str) -> Subspace:
        """
        Get a subspace by name, checking filesystem first.

        Args:
            subspace_name: Name of the subspace

        Returns:
            Subspace object

        Raises:
            NotFoundError: If subspace doesn't exist
        """
        from mind_swarm.services.path_manager import get_path_manager
        from mind_swarm.storage.core import StorageKey, StorageScope

        path_manager = get_path_manager()

        # First, check if subspace exists on filesystem
        subspace_path = None
        detected_owner = None

        # Check user subspaces FIRST if we have a user_id
        if self.user_id:
            user_path = (
                path_manager.get_user_subspaces_path(self.user_id) / subspace_name
            )
            if user_path.exists() and user_path.is_dir():
                subspace_path = user_path
                detected_owner = self.user_id

        # Only check system subspaces if not found in user path
        if not subspace_path:
            system_path = path_manager.get_system_subspaces_path() / subspace_name
            if system_path.exists() and system_path.is_dir():
                subspace_path = system_path
                detected_owner = "system"

        # If not found in expected locations, scan all users
        if not subspace_path and path_manager.user_storage:
            users = path_manager.user_storage.list_users()
            for user in users:
                user_path = (
                    path_manager.get_user_subspaces_path(user.user_id) / subspace_name
                )
                if user_path.exists() and user_path.is_dir():
                    subspace_path = user_path
                    detected_owner = user.user_id
                    break

        # If subspace directory doesn't exist, it doesn't exist
        if not subspace_path:
            raise NotFoundError(f"Subspace '{subspace_name}' not found on filesystem")

        # Try to load metadata from storage
        if detected_owner == "system":
            storage_key = StorageKey(StorageScope.SYSTEM, "subspaces", subspace_name)
            requester = "system"
        else:
            storage_key = StorageKey(
                StorageScope.USER, f"users/{detected_owner}/subspaces", subspace_name
            )
            requester = detected_owner or "unknown"

        subspace = await self.storage.get(storage_key, Subspace, requester)

        if subspace:
            # Update paths in case they've moved
            subspace.base_path = subspace_path
            subspace.work_path = subspace_path / "work"
            subspace.home_path = subspace_path / "home"
        else:
            # Create subspace object from filesystem
            # Try to load metadata from subspace.json if it exists
            metadata_path = subspace_path / "subspace.json"
            if metadata_path.exists():
                try:
                    metadata = json.loads(metadata_path.read_text())
                    subspace = Subspace(**metadata)
                    # Update paths
                    subspace.base_path = subspace_path
                    subspace.work_path = subspace_path / "work"
                    subspace.home_path = subspace_path / "home"
                except Exception as e:
                    logger.warning(
                        f"Failed to load subspace metadata for '{subspace_name}' from {metadata_path}: {e}"
                    )

            if not subspace:
                # Create minimal subspace from filesystem
                home_path = subspace_path / "home"
                agent_ids, mayor_agent_id = self._scan_agents_in_home(home_path)

                subspace = Subspace(
                    name=subspace_name,
                    owner_id=detected_owner or "system",
                    display_name=subspace_name,
                    description=f"Subspace {subspace_name}",
                    base_path=subspace_path,
                    work_path=subspace_path / "work",
                    home_path=subspace_path / "home",
                    created_at=datetime.fromtimestamp(subspace_path.stat().st_ctime),
                    updated_at=datetime.fromtimestamp(subspace_path.stat().st_mtime),
                    mayor_agent_id=mayor_agent_id,
                    agent_ids=agent_ids,
                    is_sandboxed=False,
                )

                # Save to storage for future reference
                try:
                    await self.storage.put(storage_key, subspace, requester)
                except Exception as e:
                    logger.warning(
                        f"Failed to save subspace metadata for '{subspace_name}' to storage: {e}"
                    )

        return subspace  # type: ignore[no-any-return]

    async def update_subspace(
        self, subspace_name: str, update_model: SubspaceUpdate
    ) -> Subspace:
        """
        Update a subspace.

        Args:
            subspace_name: Name of the subspace to update
            update_model: Update model with new values

        Returns:
            Updated subspace

        Raises:
            NotFoundError: If subspace doesn't exist
        """
        subspace = await self.get_subspace(subspace_name)

        # Apply updates
        update_data = update_model.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(subspace, field, value)

        subspace.updated_at = datetime.utcnow()

        # Save to storage
        from mind_swarm.storage.core import StorageKey, StorageScope

        storage_key = StorageKey(StorageScope.SYSTEM, "subspaces", subspace_name)
        await self.storage.put(storage_key, subspace, "system")

        # Update filesystem metadata
        metadata_path = subspace.base_path / "subspace.json"
        metadata_path.write_text(json.dumps(subspace.dict(), indent=2, default=str))

        logger.info(f"Updated subspace '{subspace_name}'")

        return subspace

    async def delete_subspace(self, subspace_name: str, force: bool = False) -> None:
        """
        Delete a subspace.

        Args:
            subspace_name: Name of the subspace to delete
            force: If True, delete even if agents exist

        Raises:
            NotFoundError: If subspace doesn't exist
            SubspaceError: If subspace has agents and force=False
        """
        subspace = await self.get_subspace(subspace_name)

        # Check if agents exist
        if subspace.agent_ids and not force:
            raise SubspaceError(
                f"Cannot delete subspace '{subspace_name}' with {len(subspace.agent_ids)} agents. "
                "Use force=True to delete anyway."
            )

        # Delete from storage
        from mind_swarm.storage.core import StorageKey, StorageScope

        storage_key = StorageKey(StorageScope.SYSTEM, "subspaces", subspace_name)
        await self.storage.delete(storage_key, "system")

        # Delete filesystem
        if subspace.base_path.exists():
            shutil.rmtree(subspace.base_path)

        # Unregister from PathManager's registry
        from mind_swarm.services.path_manager import get_path_manager

        path_manager = get_path_manager()
        path_manager.unregister_subspace(subspace_name)

        logger.info(
            f"Deleted subspace '{subspace_name}'",
            extra={"force": force, "had_agents": len(subspace.agent_ids)},
        )

    async def list_subspaces(self, owner_id: str | None = None) -> list[SubspaceInfo]:
        """
        List all subspaces by scanning the filesystem.

        Args:
            owner_id: Optional owner ID to filter by

        Returns:
            List of subspace info objects
        """
        from mind_swarm.services.path_manager import get_path_manager

        path_manager = get_path_manager()
        subspaces = []

        # Scan all subspace directories
        subspace_paths = []

        # 1. System subspaces
        system_subspaces_path = path_manager.get_system_subspaces_path()
        if system_subspaces_path.exists():
            for subspace_dir in system_subspaces_path.iterdir():
                if subspace_dir.is_dir() and not subspace_dir.name.startswith("."):
                    subspace_paths.append((subspace_dir, "system"))

        # 2. User subspaces - scan all registered users
        if path_manager.user_storage:
            # Get all users from user storage
            users = path_manager.user_storage.list_users()
            for user in users:
                user_subspaces_path = path_manager.get_user_subspaces_path(user.user_id)
                if user_subspaces_path.exists():
                    for subspace_dir in user_subspaces_path.iterdir():
                        if subspace_dir.is_dir() and not subspace_dir.name.startswith(
                            "."
                        ):
                            subspace_paths.append((subspace_dir, user.user_id))

        # 3. If we have a specific user_id, also check their workspace
        if self.user_id:
            user_subspaces_path = path_manager.get_user_subspaces_path(self.user_id)
            if user_subspaces_path.exists():
                for subspace_dir in user_subspaces_path.iterdir():
                    if subspace_dir.is_dir() and not subspace_dir.name.startswith("."):
                        # Avoid duplicates
                        if (subspace_dir, self.user_id) not in subspace_paths:
                            subspace_paths.append((subspace_dir, self.user_id))

        # Process each subspace directory
        for subspace_path, detected_owner in subspace_paths:
            try:
                # Try to load metadata from storage for additional info
                from mind_swarm.storage.core import StorageKey, StorageScope

                # Determine storage location based on owner
                if detected_owner == "system":
                    storage_key = StorageKey(
                        StorageScope.SYSTEM, "subspaces", subspace_path.name
                    )
                    requester = "system"
                else:
                    storage_key = StorageKey(
                        StorageScope.USER,
                        f"users/{detected_owner}/subspaces",
                        subspace_path.name,
                    )
                    requester = detected_owner or "unknown"

                # Try to get stored metadata
                stored_subspace = await self.storage.get(
                    storage_key, Subspace, requester
                )

                if stored_subspace:
                    # Use stored metadata
                    subspace = stored_subspace
                    # Update paths in case they've moved
                    subspace.base_path = subspace_path
                    subspace.work_path = subspace_path / "work"
                    subspace.home_path = subspace_path / "home"
                else:
                    # Create minimal subspace info from filesystem
                    home_path = subspace_path / "home"
                    agent_ids, mayor_agent_id = self._scan_agents_in_home(home_path)

                    # Create subspace object with minimal info
                    subspace = Subspace(
                        name=subspace_path.name,
                        owner_id=detected_owner or "system",
                        display_name=subspace_path.name,
                        description=f"Subspace {subspace_path.name}",
                        base_path=subspace_path,
                        work_path=subspace_path / "work",
                        home_path=subspace_path / "home",
                        created_at=datetime.fromtimestamp(
                            subspace_path.stat().st_ctime
                        ),
                        updated_at=datetime.fromtimestamp(
                            subspace_path.stat().st_mtime
                        ),
                        mayor_agent_id=mayor_agent_id,
                        agent_ids=agent_ids,
                        is_sandboxed=False,
                    )

                # Filter by owner if specified
                if owner_id and subspace.owner_id != owner_id:
                    continue

                # Count actual agents on disk
                agent_count = 0
                if subspace.home_path.exists():
                    agent_count = len(
                        [d for d in subspace.home_path.iterdir() if d.is_dir()]
                    )

                info = SubspaceInfo(
                    name=subspace.name,
                    owner_id=subspace.owner_id,
                    display_name=subspace.display_name,
                    description=subspace.description,
                    agent_count=agent_count,
                    mayor_agent_id=subspace.mayor_agent_id,
                    created_at=subspace.created_at,
                )
                subspaces.append(info)

            except Exception as e:
                logger.warning(
                    f"Failed to process subspace '{subspace_path.name}' at {subspace_path}: {e}",
                    exc_info=True,
                )
                continue

        # Sort by creation date (newest first)
        subspaces.sort(key=lambda s: s.created_at, reverse=True)

        return subspaces

    async def add_agent_to_subspace(
        self, subspace_name: str, agent_id: str, is_mayor: bool = False
    ) -> None:
        """
        Add an agent to a subspace.

        Args:
            subspace_name: Name of the subspace
            agent_id: ID of the agent to add
            is_mayor: Whether this is the mayor agent

        Raises:
            NotFoundError: If subspace doesn't exist
        """
        subspace = await self.get_subspace(subspace_name)

        # Add agent if not already present
        if agent_id not in subspace.agent_ids:
            subspace.agent_ids.append(agent_id)

        # Set as mayor if specified
        if is_mayor:
            subspace.mayor_agent_id = agent_id

        # Create agent home directory with full structure
        agent_home = subspace.home_path / agent_id
        self._create_agent_home_structure(agent_home)

        # Add to residents mailing list
        try:
            from mind_swarm.services.mailing_list_service import MailingListService
            from mind_swarm.services.service_registry import get_service_registry

            mailing_list_service = get_service_registry().get(MailingListService)
            if mailing_list_service:
                list_address = f"residents@{subspace_name}.local.mind-swarm.ai"
                mailing_list_service.add_member(list_address, agent_id, subspace_name)
                logger.info(f"Added {agent_id} to residents mailing list")
        except Exception as e:
            logger.warning(f"Could not add agent to mailing list: {e}")

        # Update subspace
        subspace.updated_at = datetime.utcnow()
        from mind_swarm.storage.core import StorageKey, StorageScope

        # Use user-specific storage key if user_id is provided
        if self.user_id:
            storage_key = StorageKey(
                StorageScope.USER, f"users/{self.user_id}/subspaces", subspace_name
            )
            requester = self.requester
        else:
            storage_key = StorageKey(StorageScope.SYSTEM, "subspaces", subspace_name)
            requester = self.requester or "system"

        await self.storage.put(storage_key, subspace, requester)

        logger.info(
            f"Added agent '{agent_id}' to subspace '{subspace_name}'",
            extra={"is_mayor": is_mayor},
        )

    async def remove_agent_from_subspace(
        self, subspace_name: str, agent_id: str
    ) -> None:
        """
        Remove an agent from a subspace.

        Args:
            subspace_name: Name of the subspace
            agent_id: ID of the agent to remove

        Raises:
            NotFoundError: If subspace doesn't exist
            SubspaceError: If trying to remove the mayor
        """
        subspace = await self.get_subspace(subspace_name)

        # Don't allow removing the mayor
        if agent_id == subspace.mayor_agent_id:
            raise SubspaceError("Cannot remove the mayor agent from a subspace")

        # Remove agent
        if agent_id in subspace.agent_ids:
            subspace.agent_ids.remove(agent_id)

        # Remove from residents mailing list
        try:
            from mind_swarm.services.mailing_list_service import MailingListService
            from mind_swarm.services.service_registry import get_service_registry

            mailing_list_service = get_service_registry().get(MailingListService)
            if mailing_list_service:
                list_address = f"residents@{subspace_name}.local.mind-swarm.ai"
                mailing_list_service.remove_member(
                    list_address, agent_id, subspace_name
                )
                logger.info(f"Removed {agent_id} from residents mailing list")
        except Exception as e:
            logger.warning(f"Could not remove agent from mailing list: {e}")

        # Update subspace
        subspace.updated_at = datetime.utcnow()
        from mind_swarm.storage.core import StorageKey, StorageScope

        # Use user-specific storage key if user_id is provided
        if self.user_id:
            storage_key = StorageKey(
                StorageScope.USER, f"users/{self.user_id}/subspaces", subspace_name
            )
            requester = self.requester
        else:
            storage_key = StorageKey(StorageScope.SYSTEM, "subspaces", subspace_name)
            requester = self.requester or "system"

        await self.storage.put(storage_key, subspace, requester)

        # Note: We don't delete the agent's home directory to preserve data

        logger.info(f"Removed agent '{agent_id}' from subspace '{subspace_name}'")

    async def get_agent_home_path(self, subspace_name: str, agent_id: str) -> Path:
        """
        Get the home directory path for an agent in a subspace.

        Args:
            subspace_name: Name of the subspace
            agent_id: ID of the agent

        Returns:
            Path to agent's home directory

        Raises:
            NotFoundError: If subspace doesn't exist
        """
        subspace = await self.get_subspace(subspace_name)
        return subspace.home_path / agent_id

    async def get_work_path(self, subspace_name: str) -> Path:
        """
        Get the work directory path for a subspace.

        Args:
            subspace_name: Name of the subspace

        Returns:
            Path to work directory

        Raises:
            NotFoundError: If subspace doesn't exist
        """
        subspace = await self.get_subspace(subspace_name)
        return subspace.work_path
