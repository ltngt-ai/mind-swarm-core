"""Registry for M-Brain agent types.

Loads M-brain configurations from runtime and manages their creation.
"""

from pathlib import Path
from typing import Any, cast

import yaml

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class MBrainConfig:
    """Configuration for an M-Brain agent type."""

    def __init__(self, config_dict: dict[str, Any], source_path: Path) -> None:
        """Initialize from configuration dictionary."""
        self.id = config_dict["id"]
        self.name = config_dict["name"]
        self.description = config_dict["description"]
        self.color = config_dict.get("color", "#888888")
        self.icon = config_dict.get("icon", "🧠")

        # Brain configurations
        self.brains = config_dict["brains"]
        self.starting_brain = config_dict.get("starting_brain", "knowledge")
        self.transitions = config_dict.get("transitions", {})

        # AI configuration
        self.default_ai_config = config_dict.get("default_ai_config", {})

        # Shared knowledge packs for all brains
        self.shared_knowledge_packs = config_dict.get("shared_knowledge_packs", [])

        # Brain hooks configuration
        self.brain_hooks = config_dict.get("brain_hooks", {})

        # Metadata
        self.metadata = config_dict.get("metadata", {})
        self.tags = config_dict.get("tags", [])

        # Source tracking
        self.source_path = source_path

    def get_brain_config(self, brain_name: str) -> dict[str, Any]:
        """Get configuration for a specific brain."""
        if brain_name not in self.brains:
            raise ValueError(f"Brain '{brain_name}' not found in M-brain config")
        return cast(dict[str, Any], self.brains[brain_name])


class MBrainRegistry:
    """Registry for M-Brain agent types."""

    def __init__(self) -> None:
        """Initialize the registry."""
        self._configs: dict[str, MBrainConfig] = {}
        self._runtime_path: Path | None = None

    def set_runtime_path(self, runtime_path: Path) -> None:
        """Set the runtime path for loading configurations."""
        self._runtime_path = runtime_path
        logger.info(f"M-Brain registry runtime path set to: {runtime_path}")

    def load_from_runtime(self) -> None:
        """Load all M-Brain configurations from runtime."""
        if not self._runtime_path:
            logger.warning("No runtime path set for M-Brain registry")
            return

        # Use PathManager for consistent agent types path resolution
        from mind_swarm.services.path_manager import get_path_manager

        path_manager = get_path_manager()
        mbrain_dir = path_manager.get_agent_types_path()
        if not mbrain_dir.exists():
            logger.info(f"No agent_types directory found at {mbrain_dir}")
            return

        logger.info(f"Loading M-Brain configurations from {mbrain_dir}")

        # Load all YAML files except schema
        for yaml_file in mbrain_dir.glob("*.yaml"):
            if yaml_file.name == "schema.yaml":
                continue

            try:
                self._load_config_file(yaml_file)
            except Exception as e:
                logger.error(f"Failed to load M-Brain config {yaml_file}: {e}")

    def _load_config_file(self, file_path: Path) -> None:
        """Load a single M-Brain configuration file."""
        with open(file_path) as f:
            config_data = yaml.safe_load(f)

        # Validate required fields
        required_fields = ["id", "name", "description", "brains"]
        for field in required_fields:
            if field not in config_data:
                raise ValueError(f"Missing required field '{field}' in {file_path}")

        # Create config object
        config = MBrainConfig(config_data, file_path)

        # Check for duplicate IDs
        if config.id in self._configs:
            logger.warning(f"Duplicate M-Brain ID '{config.id}' found in {file_path}")

        self._configs[config.id] = config
        logger.debug(f"Loaded M-Brain config '{config.id}' from {file_path}")

    def get_config(self, agent_id: str) -> MBrainConfig | None:
        """Get M-Brain configuration by ID."""
        return self._configs.get(agent_id)

    def list_configs(self) -> dict[str, MBrainConfig]:
        """Get all loaded M-Brain configurations."""
        return self._configs.copy()

    def has_config(self, agent_id: str) -> bool:
        """Check if an M-Brain configuration exists."""
        return agent_id in self._configs


# Global registry instance
_registry: MBrainRegistry | None = None


def get_mbrain_registry() -> MBrainRegistry:
    """Get the global M-Brain registry instance."""
    global _registry
    if _registry is None:
        _registry = MBrainRegistry()
    return _registry
