"""
Runtime component loader infrastructure.

This module implements the core runtime loading functionality
for discovering and loading components from runtime repositories.
"""

import importlib.util
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import yaml

from mindswarm.core.exceptions import RuntimeError as MindSwarmRuntimeError
from mindswarm.core.logging import get_logger

from .discovery import ComponentDiscovery
from .validator import ComponentValidator, ValidationResult

logger = get_logger(__name__)


@dataclass
class LoadedComponent:
    """Represents a loaded runtime component."""
    id: str
    name: str
    type: str
    data: dict[str, Any]
    path: Path
    module: Optional[Any] = None
    validation: Optional[ValidationResult] = None


class RuntimeLoader:
    """
    Core runtime data loader.

    Discovers, validates, and loads runtime components from
    configured repository paths.
    """

    def __init__(self, runtime_paths: list[Path]) -> None:
        """Initialize runtime loader with repository paths."""
        self.runtime_paths = [Path(p) for p in runtime_paths]
        self.validator = ComponentValidator(self.runtime_paths)
        self.discovery = ComponentDiscovery(self.runtime_paths)
        self.loaded_components: dict[str, LoadedComponent] = {}

        # Ensure paths exist
        for path in self.runtime_paths:
            if not path.exists():
                logger.warning(
                    "Runtime path does not exist",
                    path=str(path)
                )

        logger.info(
            "Runtime loader initialized",
            runtime_paths=[str(p) for p in self.runtime_paths]
        )

        # Hot reload system (lazy initialized)
        self._hot_reloader = None

    def discover_runtime_data(self) -> dict[str, Any]:
        """Discover all runtime components."""
        logger.info("Starting runtime component discovery")

        discovered = {
            "agents": [],
            "tools": [],
            "knowledge": [],
            "templates": [],
            "summary": {
                "total": 0,
                "by_type": {},
                "by_repository": {}
            }
        }

        for runtime_path in self.runtime_paths:
            if not runtime_path.exists():
                continue

            repo_name = runtime_path.name

            # Discover each component type
            for component_type in ["agents", "tools", "knowledge", "templates"]:
                type_path = runtime_path / component_type
                if type_path.exists() and type_path.is_dir():
                    components = self._discover_components_in_dir(
                        type_path,
                        component_type.rstrip('s')  # Remove plural
                    )
                    discovered[component_type].extend(components)

                    # Update summary
                    count = len(components)
                    discovered["summary"]["total"] += count
                    discovered["summary"]["by_type"][component_type] = \
                        discovered["summary"]["by_type"].get(component_type, 0) + count
                    discovered["summary"]["by_repository"][repo_name] = \
                        discovered["summary"]["by_repository"].get(repo_name, 0) + count

        logger.info(
            "Runtime discovery complete",
            total=discovered["summary"]["total"],
            by_type=discovered["summary"]["by_type"]
        )

        return discovered

    def _discover_components_in_dir(
        self,
        directory: Path,
        component_type: str
    ) -> list[dict[str, Any]]:
        """Discover components in a directory."""
        components = []

        # Look for JSON definitions (recursively)
        for json_file in directory.glob("**/*.json"):
            try:
                with open(json_file) as f:
                    data = json.load(f)

                # Add metadata
                data["_source_path"] = str(json_file)
                data["_component_type"] = component_type
                components.append(data)

            except Exception as e:
                logger.warning(
                    "Failed to load component file",
                    file=str(json_file),
                    error=str(e)
                )

        # Look for YAML definitions (recursively)
        for yaml_file in directory.glob("**/*.yaml"):
            # Skip schema files
            if yaml_file.name == "schema.yaml":
                continue

            try:
                with open(yaml_file) as f:
                    data = yaml.safe_load(f)

                # Add metadata
                data["_source_path"] = str(yaml_file)
                data["_component_type"] = component_type
                components.append(data)

            except Exception as e:
                logger.warning(
                    "Failed to load component file",
                    file=str(yaml_file),
                    error=str(e)
                )

        # Look for YML definitions (recursively)
        for yml_file in directory.glob("**/*.yml"):
            # Skip schema files
            if yml_file.name == "schema.yml":
                continue

            try:
                with open(yml_file) as f:
                    data = yaml.safe_load(f)

                # Add metadata
                data["_source_path"] = str(yml_file)
                data["_component_type"] = component_type
                components.append(data)

            except Exception as e:
                logger.warning(
                    "Failed to load component file",
                    file=str(yml_file),
                    error=str(e)
                )

        # Look for Python modules (recursively)
        for py_file in directory.glob("**/*.py"):
            if py_file.name.startswith("_"):
                continue

            try:
                # Extract metadata from Python file
                # This is simplified - real implementation would parse AST
                metadata = {
                    "name": py_file.stem,
                    "_source_path": str(py_file),
                    "_component_type": component_type,
                    "_is_python": True
                }
                components.append(metadata)

            except Exception as e:
                logger.warning(
                    "Failed to analyze Python component",
                    file=str(py_file),
                    error=str(e)
                )

        return components

    def load_agents(self) -> dict[str, LoadedComponent]:
        """Load agent definitions from runtime repository."""
        loaded = {}
        discovered = self.discover_runtime_data()

        for agent_data in discovered["agents"]:
            try:
                agent_id = agent_data.get("id", agent_data.get("name", "unknown"))

                # Validate agent
                validation = self.validator.validate_component(agent_data, "agent")

                if validation.valid:
                    component = LoadedComponent(
                        id=agent_id,
                        name=agent_data.get("name", agent_id),
                        type="agent",
                        data=agent_data,
                        path=Path(agent_data["_source_path"]),
                        validation=validation
                    )

                    loaded[agent_id] = component
                    self.loaded_components[f"agent:{agent_id}"] = component

                    logger.debug(
                        "Agent loaded successfully",
                        agent_id=agent_id,
                        name=component.name
                    )
                else:
                    logger.warning(
                        "Agent validation failed",
                        agent_id=agent_id,
                        errors=validation.errors
                    )

            except Exception as e:
                logger.error(
                    "Failed to load agent",
                    agent_data=agent_data,
                    error=str(e)
                )

        logger.info(
            "Agent loading complete",
            loaded=len(loaded),
            total=len(discovered["agents"])
        )

        return loaded

    def load_tools(self) -> dict[str, LoadedComponent]:
        """Load tool implementations from runtime repository."""
        loaded = {}
        discovered = self.discover_runtime_data()

        for tool_data in discovered["tools"]:
            try:
                tool_name = tool_data.get("name", "unknown")

                # Validate tool
                validation = self.validator.validate_component(tool_data, "tool")

                if validation.valid or tool_data.get("_is_python"):
                    component = LoadedComponent(
                        id=tool_name,
                        name=tool_name,
                        type="tool",
                        data=tool_data,
                        path=Path(tool_data["_source_path"]),
                        validation=validation
                    )

                    # Load Python module if applicable
                    if tool_data.get("_is_python"):
                        module = self._load_python_module(component.path)
                        component.module = module

                    loaded[tool_name] = component
                    self.loaded_components[f"tool:{tool_name}"] = component

                    logger.debug(
                        "Tool loaded successfully",
                        tool_name=tool_name
                    )
                else:
                    logger.warning(
                        "Tool validation failed",
                        tool_name=tool_name,
                        errors=validation.errors
                    )

            except Exception as e:
                logger.error(
                    "Failed to load tool",
                    tool_data=tool_data,
                    error=str(e)
                )

        logger.info(
            "Tool loading complete",
            loaded=len(loaded),
            total=len(discovered["tools"])
        )

        return loaded

    def load_knowledge(self) -> dict[str, LoadedComponent]:
        """Load knowledge packs from runtime repository."""
        loaded = {}
        discovered = self.discover_runtime_data()

        for knowledge_data in discovered["knowledge"]:
            try:
                knowledge_id = knowledge_data.get("id", knowledge_data.get("name", "unknown"))

                # Validate knowledge pack
                validation = self.validator.validate_component(knowledge_data, "knowledge")

                if validation.valid:
                    component = LoadedComponent(
                        id=knowledge_id,
                        name=knowledge_data.get("name", knowledge_id),
                        type="knowledge",
                        data=knowledge_data,
                        path=Path(knowledge_data["_source_path"]),
                        validation=validation
                    )

                    loaded[knowledge_id] = component
                    self.loaded_components[f"knowledge:{knowledge_id}"] = component

                    logger.debug(
                        "Knowledge pack loaded successfully",
                        knowledge_id=knowledge_id,
                        name=component.name
                    )
                else:
                    logger.warning(
                        "Knowledge pack validation failed",
                        knowledge_id=knowledge_id,
                        errors=validation.errors
                    )

            except Exception as e:
                logger.error(
                    "Failed to load knowledge pack",
                    knowledge_data=knowledge_data,
                    error=str(e)
                )

        logger.info(
            "Knowledge loading complete",
            loaded=len(loaded),
            total=len(discovered["knowledge"])
        )

        return loaded

    def load_templates(self) -> dict[str, LoadedComponent]:
        """Load templates from runtime repository."""
        loaded = {}
        discovered = self.discover_runtime_data()

        for template_data in discovered["templates"]:
            try:
                template_id = template_data.get("id", template_data.get("name", "unknown"))

                # Validate template
                validation = self.validator.validate_component(template_data, "template")

                if validation.valid:
                    component = LoadedComponent(
                        id=template_id,
                        name=template_data.get("name", template_id),
                        type="template",
                        data=template_data,
                        path=Path(template_data["_source_path"]),
                        validation=validation
                    )

                    loaded[template_id] = component
                    self.loaded_components[f"template:{template_id}"] = component

                    logger.debug(
                        "Template loaded successfully",
                        template_id=template_id,
                        name=component.name
                    )
                else:
                    logger.warning(
                        "Template validation failed",
                        template_id=template_id,
                        errors=validation.errors
                    )

            except Exception as e:
                logger.error(
                    "Failed to load template",
                    template_data=template_data,
                    error=str(e)
                )

        logger.info(
            "Template loading complete",
            loaded=len(loaded),
            total=len(discovered["templates"])
        )

        return loaded

    def _load_python_module(self, module_path: Path) -> Optional[Any]:
        """Dynamically load a Python module."""
        try:
            # Create module name from path
            module_name = f"mindswarm.runtime.dynamic.{module_path.stem}"

            # Load module from file
            spec = importlib.util.spec_from_file_location(module_name, module_path)
            if spec and spec.loader:
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                spec.loader.exec_module(module)

                logger.debug(
                    "Python module loaded",
                    module_name=module_name,
                    path=str(module_path)
                )

                return module

        except Exception as e:
            logger.error(
                "Failed to load Python module",
                path=str(module_path),
                error=str(e)
            )

        return None

    def validate_runtime_data(self) -> dict[str, Any]:
        """Validate all loaded runtime data."""
        results = {
            "valid": True,
            "total_components": len(self.loaded_components),
            "validation_results": {},
            "summary": {
                "valid": 0,
                "invalid": 0,
                "warnings": 0
            }
        }

        for component_key, component in self.loaded_components.items():
            if component.validation:
                results["validation_results"][component_key] = {
                    "valid": component.validation.valid,
                    "errors": component.validation.errors,
                    "warnings": component.validation.warnings
                }

                if component.validation.valid:
                    results["summary"]["valid"] += 1
                else:
                    results["summary"]["invalid"] += 1
                    results["valid"] = False

                if component.validation.warnings:
                    results["summary"]["warnings"] += len(component.validation.warnings)

        logger.info(
            "Runtime validation complete",
            valid=results["summary"]["valid"],
            invalid=results["summary"]["invalid"],
            warnings=results["summary"]["warnings"]
        )

        return results

    def load_all(self) -> dict[str, dict[str, LoadedComponent]]:
        """Load all runtime components."""
        logger.info("Loading all runtime components")

        results = {
            "agents": self.load_agents(),
            "tools": self.load_tools(),
            "knowledge": self.load_knowledge(),
            "templates": self.load_templates()
        }

        total = sum(len(components) for components in results.values())

        logger.info(
            "All runtime components loaded",
            total=total,
            agents=len(results["agents"]),
            tools=len(results["tools"]),
            knowledge=len(results["knowledge"]),
            templates=len(results["templates"])
        )

        return results

    def get_component(self, component_key: str) -> Optional[LoadedComponent]:
        """Get a loaded component by its key (e.g., 'agent:assistant')."""
        return self.loaded_components.get(component_key)

    def enable_hot_reload(self) -> 'HotReloader':
        """
        Enable hot reload for this runtime loader.

        Returns:
            HotReloader instance that can be used to control watching
        """
        if self._hot_reloader is not None:
            logger.warning("Hot reload already enabled")
            return self._hot_reloader

        try:
            from .hot_reload import create_hot_reload_system
            self._hot_reloader = create_hot_reload_system(self)
            self._hot_reloader.start_watching()
            logger.info("Hot reload enabled for runtime loader")
            return self._hot_reloader
        except ImportError as e:
            logger.error(f"Failed to enable hot reload: {e}")
            raise MindSwarmRuntimeError("Hot reload system not available") from e

    def disable_hot_reload(self):
        """Disable hot reload for this runtime loader."""
        if self._hot_reloader is not None:
            self._hot_reloader.stop_watching()
            self._hot_reloader = None
            logger.info("Hot reload disabled for runtime loader")

    def is_hot_reload_enabled(self) -> bool:
        """Check if hot reload is enabled."""
        return self._hot_reloader is not None and self._hot_reloader.is_watching
