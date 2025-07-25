"""Centralized sandbox management for all agents.

Handles creation, lifecycle, and cleanup of sandboxed environments.
Ensures proper isolation and resource management.
"""

import shutil
import subprocess
from pathlib import Path

from mind_swarm.core.logging import get_logger

from .agent_sandbox import AgentSandbox

logger = get_logger(__name__)


class SandboxManager:
    """Manages sandboxed execution environments for agents.

    This service provides:
    - Sandbox creation and lifecycle management
    - Resource tracking and cleanup
    - Bubblewrap availability checking
    - Security policy enforcement
    """

    def __init__(self) -> None:
        """Initialize the sandbox manager."""
        self._sandboxes: dict[str, AgentSandbox] = {}
        self._bubblewrap_path: str | None = None
        self._check_bubblewrap()

    def _check_bubblewrap(self) -> None:
        """Verify bubblewrap is installed and accessible.

        Note: This runs synchronously during __init__ because:
        1. SandboxManager is a singleton created once at startup
        2. We need to fail fast if bubblewrap is not available
        3. The check is quick and only runs once
        """
        # Try to find bwrap in PATH
        bwrap_path = shutil.which("bwrap")

        if not bwrap_path:
            # Check common locations
            common_paths = [
                "/usr/bin/bwrap",
                "/bin/bwrap",
                "/usr/local/bin/bwrap",
            ]
            for path in common_paths:
                if Path(path).exists():
                    bwrap_path = path
                    break

        if not bwrap_path:
            raise RuntimeError(
                "Bubblewrap (bwrap) not found. Please install it:\n"
                "  Ubuntu/Debian: sudo apt-get install bubblewrap\n"
                "  Fedora/RHEL: sudo dnf install bubblewrap\n"
                "  Arch: sudo pacman -S bubblewrap\n"
                "\nSandboxing is required for agent security."
            )

        # Verify it's executable
        try:
            result = subprocess.run(
                [bwrap_path, "--version"], capture_output=True, text=True, timeout=5
            )
            if result.returncode != 0:
                raise RuntimeError(f"Bubblewrap found but not working: {result.stderr}")

            version_line = result.stdout.strip().split("\n")[0]
            logger.info(f"Bubblewrap found: {bwrap_path} ({version_line})")

        except subprocess.TimeoutExpired as e:
            raise RuntimeError(
                "Bubblewrap found but timed out during version check"
            ) from e
        except Exception as e:
            raise RuntimeError(f"Error checking bubblewrap: {e}") from e

        self._bubblewrap_path = bwrap_path

    def get_sandbox(
        self, agent_id: str, subspace_name: str, subspace_path: Path, user_id: str
    ) -> AgentSandbox:
        """Get or create a sandbox for an agent.

        Args:
            agent_id: Unique identifier for the agent
            subspace_name: Name of the subspace
            subspace_path: Path to the subspace directory
            user_id: User ID that owns this agent

        Returns:
            AgentSandbox instance for the agent

        Raises:
            ValueError: If parameters are invalid
            RuntimeError: If sandbox creation fails
        """
        # Validate inputs
        if not agent_id or not subspace_name or not user_id:
            raise ValueError("agent_id, subspace_name, and user_id are required")

        if not subspace_path or not subspace_path.exists():
            raise ValueError(f"Invalid subspace path: {subspace_path}")

        # Create unique key for this sandbox
        sandbox_key = f"{user_id}:{subspace_name}:{agent_id}"

        # Return existing sandbox if available
        if sandbox_key in self._sandboxes:
            logger.debug(f"Returning existing sandbox for agent {agent_id}")
            return self._sandboxes[sandbox_key]

        # Create new sandbox
        try:
            sandbox = AgentSandbox(
                agent_id=agent_id,
                subspace_name=subspace_name,
                subspace_path=subspace_path,
                user_id=user_id,
                bubblewrap_path=self._bubblewrap_path or "bwrap",
            )

            self._sandboxes[sandbox_key] = sandbox
            logger.info(
                f"Created new sandbox for agent {agent_id} in "
                f"subspace {subspace_name} (user: {user_id})"
            )

            return sandbox

        except Exception as e:
            logger.error(f"Failed to create sandbox for agent {agent_id}: {e}")
            raise RuntimeError(f"Sandbox creation failed: {e}") from e

    async def cleanup_sandbox(
        self, agent_id: str, user_id: str, subspace_name: str
    ) -> None:
        """Clean up sandbox resources for an agent.

        Args:
            agent_id: Agent identifier
            user_id: User identifier
            subspace_name: Subspace name
        """
        sandbox_key = f"{user_id}:{subspace_name}:{agent_id}"

        if sandbox_key in self._sandboxes:
            # Future: Add any cleanup needed (kill processes, clean tmpfs, etc.)
            # For now, just remove from tracking
            del self._sandboxes[sandbox_key]
            logger.info(f"Cleaned up sandbox for agent {agent_id}")

    def get_sandbox_count(self) -> int:
        """Get the number of active sandboxes."""
        return len(self._sandboxes)

    def list_sandboxes(self) -> list[dict]:
        """List all active sandboxes.

        Returns:
            List of sandbox info dictionaries
        """
        sandboxes = []
        for key, sandbox in self._sandboxes.items():
            user_id, subspace_name, agent_id = key.split(":")
            sandboxes.append(
                {
                    "agent_id": agent_id,
                    "subspace_name": subspace_name,
                    "user_id": user_id,
                    "subspace_path": str(sandbox.subspace_path),
                }
            )
        return sandboxes

    async def cleanup_all(self) -> None:
        """Clean up all sandboxes (e.g., on shutdown)."""
        logger.info(f"Cleaning up {len(self._sandboxes)} sandboxes")

        # Copy keys to avoid modification during iteration
        sandbox_keys = list(self._sandboxes.keys())

        for key in sandbox_keys:
            user_id, subspace_name, agent_id = key.split(":")
            await self.cleanup_sandbox(agent_id, user_id, subspace_name)

        logger.info("All sandboxes cleaned up")


# Global sandbox manager instance
_sandbox_manager: SandboxManager | None = None


def get_sandbox_manager() -> SandboxManager:
    """Get the global sandbox manager instance.

    Returns:
        The singleton SandboxManager instance
    """
    global _sandbox_manager
    if _sandbox_manager is None:
        _sandbox_manager = SandboxManager()
    return _sandbox_manager


def initialize_sandbox_manager() -> SandboxManager:
    """Initialize the global sandbox manager.

    This should be called during server startup.

    Returns:
        The initialized SandboxManager instance
    """
    global _sandbox_manager
    _sandbox_manager = SandboxManager()
    logger.info("Sandbox manager initialized")
    return _sandbox_manager
