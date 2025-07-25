"""
Component discovery infrastructure.

This module will implement the component discovery system
as defined in Phase 3.1 (Issue #322).
"""

from pathlib import Path
from typing import Any

import yaml

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class ComponentDiscovery:
    """
    Component discovery system for runtime repositories.

    This is a placeholder implementation that will be completed
    in Phase 3.1 - Implement Runtime Component Discovery.
    """

    def __init__(self, runtime_paths: list[Path]) -> None:
        """Initialize component discovery with runtime paths."""
        self.runtime_paths = [Path(p) for p in runtime_paths]
        logger.info(
            "Component discovery initialized",
            runtime_paths=[str(p) for p in self.runtime_paths],
        )

    def discover_all_components(self) -> dict[str, Any]:
        """Discover all components across all runtime repositories."""
        logger.info("Starting component discovery")

        agent_types = self.discover_agent_types()
        tools = self.discover_tools()
        knowledge = self.discover_knowledge()

        total = len(agent_types) + len(tools) + len(knowledge)

        # Calculate by_repository breakdown
        by_repository: dict[str, Any] = {}
        all_components = agent_types + tools + knowledge

        for component in all_components:
            source_path = Path(component.get("_source_path", ""))
            # Find which runtime path this component belongs to
            repo_name = None
            for runtime_path in self.runtime_paths:
                try:
                    # Check if source_path is relative to this runtime_path
                    source_path.relative_to(runtime_path)
                    repo_name = runtime_path.name
                    break
                except ValueError:
                    continue

            if repo_name:
                by_repository[repo_name] = by_repository.get(repo_name, 0) + 1

        return {
            "agent_types": agent_types,
            "tools": tools,
            "knowledge": knowledge,
            "summary": {
                "total": total,
                "by_type": {
                    "agent_types": len(agent_types),
                    "tools": len(tools),
                    "knowledge": len(knowledge),
                },
                "by_repository": by_repository,
            },
        }

    def discover_agent_types(self) -> list[dict[str, Any]]:
        """Discover agent type definitions."""
        agent_types = []

        for runtime_path in self.runtime_paths:
            # Use PathManager to get agent types directory for this runtime path
            # For now, we'll construct it directly but in the future we should
            # enhance PathManager to handle multiple runtime paths
            agent_types_dir = runtime_path / "agent_types"
            if agent_types_dir.exists():
                for yaml_file in agent_types_dir.glob("**/*.yaml"):
                    # Skip schema files
                    if yaml_file.name == "schema.yaml":
                        continue

                    try:
                        with open(yaml_file, encoding="utf-8") as f:
                            agent_type_data = yaml.safe_load(f)

                        # Add metadata about the source
                        agent_type_data["_source_path"] = str(yaml_file)
                        agent_type_data["_component_type"] = "agent_type"
                        agent_types.append(agent_type_data)

                    except Exception as e:
                        logger.warning(
                            f"Failed to load agent type from {yaml_file}: {e}"
                        )

        return agent_types

    def discover_tools(self) -> list[dict[str, Any]]:
        """Discover tool implementations.

        NOTE: M-brain agents use the TOOLS_BY_CATEGORY registry in mbrain_modules/tools/__init__.py
        This method returns empty list since YAML-based tools are no longer supported.
        """
        return []

    def discover_knowledge(self) -> list[dict[str, Any]]:
        """Discover knowledge packs."""
        # Placeholder - will be implemented in Issue #322
        return []
