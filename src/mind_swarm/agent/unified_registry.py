"""Unified registry for both traditional and M-Brain agents.

This registry loads configurations from both agent_types/ and mbrain_agent_types/
directories and provides a single interface for agent creation.
"""

from pathlib import Path
from typing import Optional, Union

from mind_swarm.core.logging import get_logger
from mind_swarm.runtime.runtime_config import get_runtime_config

from .mbrain.mbrain_registry import get_mbrain_registry

logger = get_logger(__name__)


class UnifiedAgentRegistry:
    """Manages both traditional and M-brain agent types."""

    def __init__(self) -> None:
        """Initialize the unified registry."""
        self.traditional_agents: dict[str, dict] = {}
        self.mbrain_registry = get_mbrain_registry()
        self._loaded = False

    def load_all(self) -> None:
        """Load all agent configurations from runtime."""
        if self._loaded:
            return

        runtime_config = get_runtime_config()
        runtime_path = runtime_config.get_runtime_path()

        if not runtime_path:
            logger.warning("No runtime path configured")
            return

        # Load traditional agents
        self._load_traditional_agents(runtime_path)

        # Load M-brain agents
        self.mbrain_registry.set_runtime_path(runtime_path)
        self.mbrain_registry.load_from_runtime()

        self._loaded = True
        self._check_for_duplicates()

    def _load_traditional_agents(self, runtime_path: Path) -> None:
        """Load traditional agent configurations."""
        agent_types_dir = runtime_path / "agent_types"
        if not agent_types_dir.exists():
            logger.info(f"No agent_types directory found at {agent_types_dir}")
            return

        logger.info(f"Loading traditional agent configurations from {agent_types_dir}")

        # Import here to avoid circular dependency
        from mind_swarm.runtime.agent_loader import load_agent_types_from_directory

        # Load configs
        configs = load_agent_types_from_directory(agent_types_dir)

        for config in configs:
            agent_id = config.get("agent_type")
            if agent_id:
                self.traditional_agents[agent_id] = config
                logger.info(f"Loaded traditional agent '{agent_id}'")

    def _check_for_duplicates(self) -> None:
        """Check for duplicate agent IDs across both systems."""
        mbrain_configs = self.mbrain_registry.list_configs()

        for agent_id in self.traditional_agents:
            if agent_id in mbrain_configs:
                logger.error(
                    f"Duplicate agent ID '{agent_id}' found in both "
                    "traditional and M-brain configurations!"
                )

    def get_agent_type(self, agent_id: str) -> Optional[str]:
        """Determine if an agent is traditional or mbrain."""
        if agent_id in self.traditional_agents:
            return "traditional"
        elif self.mbrain_registry.has_config(agent_id):
            return "mbrain"
        return None

    def get_agent_config(self, agent_id: str) -> Optional[Union[dict, object]]:
        """Get agent configuration regardless of type."""
        if agent_id in self.traditional_agents:
            return self.traditional_agents[agent_id]
        return self.mbrain_registry.get_config(agent_id)

    def list_all_agents(self) -> dict[str, str]:
        """List all available agents with their types."""
        agents = {}

        # Add traditional agents
        for agent_id in self.traditional_agents:
            agents[agent_id] = "traditional"

        # Add M-brain agents
        for agent_id in self.mbrain_registry.list_configs():
            agents[agent_id] = "mbrain"

        return agents

    def has_agent(self, agent_id: str) -> bool:
        """Check if an agent configuration exists."""
        return agent_id in self.traditional_agents or self.mbrain_registry.has_config(
            agent_id
        )


# Global instance
_unified_registry: Optional[UnifiedAgentRegistry] = None


def get_unified_registry() -> UnifiedAgentRegistry:
    """Get the global unified agent registry."""
    global _unified_registry
    if _unified_registry is None:
        _unified_registry = UnifiedAgentRegistry()
        _unified_registry.load_all()
    return _unified_registry
