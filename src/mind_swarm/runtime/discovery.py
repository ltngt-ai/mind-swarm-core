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
        templates = self.discover_templates()

        total = len(agent_types) + len(tools) + len(knowledge) + len(templates)

        # Calculate by_repository breakdown
        by_repository: dict[str, Any] = {}
        all_components = agent_types + tools + knowledge + templates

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
            "templates": templates,
            "summary": {
                "total": total,
                "by_type": {
                    "agent_types": len(agent_types),
                    "tools": len(tools),
                    "knowledge": len(knowledge),
                    "templates": len(templates),
                },
                "by_repository": by_repository,
            },
        }

    def discover_agent_types(self) -> list[dict[str, Any]]:
        """Discover agent type definitions."""
        agent_types = []
        for runtime_path in self.runtime_paths:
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
        """Discover tool implementations."""
        tools = []
        for runtime_path in self.runtime_paths:
            tools_dir = runtime_path / "tools"
            if tools_dir.exists():
                # Discover tools recursively in all subdirectories
                for yaml_file in tools_dir.glob("**/*.yaml"):
                    # Skip schema files
                    if yaml_file.name == "schema.yaml":
                        continue

                    try:
                        with open(yaml_file, encoding="utf-8") as f:
                            tool_data = yaml.safe_load(f)

                        # Add metadata about the source
                        tool_data["_source_path"] = str(yaml_file)
                        tool_data["_component_type"] = "tool"

                        # Extract tool_set from the directory structure
                        # e.g., tools/communication/send_mail.yaml -> tool_set = "communication"
                        relative_path = yaml_file.relative_to(tools_dir)
                        if len(relative_path.parts) > 1:
                            tool_data["_tool_set"] = relative_path.parts[0]
                        else:
                            tool_data["_tool_set"] = "general"

                        # Try to find corresponding Python file
                        python_file = yaml_file.with_suffix(".py")
                        if python_file.exists():
                            tool_data["_python_path"] = str(python_file)
                            tool_data["_has_implementation"] = True
                        else:
                            tool_data["_has_implementation"] = False

                        tools.append(tool_data)

                    except Exception as e:
                        logger.warning(f"Failed to load tool from {yaml_file}: {e}")

        logger.info(f"Discovered {len(tools)} tools from runtime repositories")
        return tools

    def discover_knowledge(self) -> list[dict[str, Any]]:
        """Discover knowledge packs."""
        # Placeholder - will be implemented in Issue #322
        return []

    def discover_templates(self) -> list[dict[str, Any]]:
        """Discover templates (Jinja2 .j2 files)."""
        templates = []
        for runtime_path in self.runtime_paths:
            templates_dir = runtime_path / "templates"
            if templates_dir.exists():
                # Discover Jinja2 template files
                for j2_file in templates_dir.glob("**/*.j2"):
                    try:
                        # For templates, we create metadata based on the file structure
                        relative_path = j2_file.relative_to(templates_dir)
                        template_id = (
                            str(relative_path).replace("/", "_").replace(".j2", "")
                        )

                        # Read the template content
                        with open(j2_file, encoding="utf-8") as f:
                            content = f.read()

                        template_data = {
                            "id": template_id,
                            "name": j2_file.stem,
                            "content": content,  # Include the actual template content
                            "path": str(relative_path),
                            "content_type": "jinja2",
                            "_source_path": str(j2_file),
                            "_component_type": "template",
                        }

                        templates.append(template_data)

                    except Exception as e:
                        logger.warning(f"Failed to load template from {j2_file}: {e}")

        logger.info(f"Discovered {len(templates)} templates from runtime repositories")
        return templates
