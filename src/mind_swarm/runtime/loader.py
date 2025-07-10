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
from typing import TYPE_CHECKING, Any

import yaml

from mind_swarm.core.exceptions import RuntimeError as Mind_SwarmRuntimeError
from mind_swarm.core.logging import get_logger

from .discovery import ComponentDiscovery
from .validator import ComponentValidator, ValidationResult

if TYPE_CHECKING:
    from .hot_reload import HotReloader

logger = get_logger(__name__)


@dataclass
class LoadedComponent:
    """Represents a loaded runtime component."""

    id: str
    name: str
    type: str
    data: dict[str, Any]
    path: Path
    module: Any | None = None
    validation: ValidationResult | None = None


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

        # Add runtime paths to sys.path so imports work
        for path in self.runtime_paths:
            path_str = str(path.resolve())
            if path_str not in sys.path:
                sys.path.insert(0, path_str)
                logger.debug(f"Added runtime path to sys.path: {path_str}")

            # Also add as mindswarm.runtime if it's the main runtime
            if path.name == "mindswarm-runtime":
                parent_path = str(path.parent.resolve())
                if parent_path not in sys.path:
                    sys.path.insert(0, parent_path)
                    logger.debug(f"Added parent path to sys.path: {parent_path}")

        # Ensure paths exist
        for path in self.runtime_paths:
            if not path.exists():
                logger.warning("Runtime path does not exist", path=str(path))

        logger.info(
            "Runtime loader initialized",
            runtime_paths=[str(p) for p in self.runtime_paths],
        )

        # Hot reload system (lazy initialized)
        self._hot_reloader: HotReloader | None = None

    def discover_runtime_data(self) -> dict[str, Any]:
        """Discover all runtime components using ComponentDiscovery."""
        return self.discovery.discover_all_components()

    def _discover_components_in_dir(
        self, directory: Path, component_type: str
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
                    "Failed to load component file", file=str(json_file), error=str(e)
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
                    "Failed to load component file", file=str(yaml_file), error=str(e)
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
                    "Failed to load component file", file=str(yml_file), error=str(e)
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
                    "_is_python": True,
                }
                components.append(metadata)

            except Exception as e:
                logger.warning(
                    "Failed to analyze Python component",
                    file=str(py_file),
                    error=str(e),
                )

        return components

    def load_agent_types(self) -> dict[str, LoadedComponent]:
        """Load agent type definitions from runtime repository."""
        loaded = {}
        discovered = self.discover_runtime_data()

        # Load traditional agent types
        for agent_type_data in discovered["agent_types"]:
            try:
                # For agent types, use agent_type as the ID, or derive from filename
                agent_type_id = agent_type_data.get("agent_type")
                if not agent_type_id:
                    # Fallback to filename without extension
                    source_path = Path(
                        agent_type_data.get("_source_path", "unknown.yaml")
                    )
                    agent_type_id = source_path.stem

                # Validate agent type
                validation = self.validator.validate_component(
                    agent_type_data, "agent_type"
                )

                if validation.valid:
                    component = LoadedComponent(
                        id=agent_type_id,
                        name=agent_type_data.get("name", agent_type_id),
                        type="agent_type",
                        data=agent_type_data,
                        path=Path(agent_type_data["_source_path"]),
                        validation=validation,
                    )

                    loaded[agent_type_id] = component
                    self.loaded_components[f"agent_type:{agent_type_id}"] = component

                    logger.debug(
                        "Agent type loaded successfully",
                        agent_type_id=agent_type_id,
                        name=component.name,
                    )
                else:
                    logger.error(
                        "Agent type validation failed",
                        agent_type_id=agent_type_id,
                        errors=validation.errors,
                        warnings=validation.warnings,
                    )
                    # Raise error for agent type validation failures
                    raise ValueError(
                        f"Agent type '{agent_type_id}' failed validation: {'; '.join(validation.errors)}"
                    )

            except Exception as e:
                agent_type_id = agent_type_data.get(
                    "agent_type", agent_type_data.get("_source_path", "unknown")
                )
                logger.error(
                    f"Failed to load agent type '{agent_type_id}': {str(e)}",
                    agent_type_id=agent_type_id,
                    source_path=agent_type_data.get("_source_path"),
                    error=str(e),
                )
                # Re-raise to preserve the error
                raise

        logger.info(
            "Agent type loading complete",
            loaded=len(loaded),
            total=len(discovered["agent_types"]),
        )

        return loaded

    def load_tools(self) -> dict[str, dict[str, Any]]:
        """Load tool implementations from runtime repository."""
        loaded = {}
        discovered = self.discover_runtime_data()

        logger.info(
            f"Starting tool loading, discovered {len(discovered['tools'])} potential tools"
        )

        for tool_data in discovered["tools"]:
            yaml_path = Path(tool_data["_source_path"])
            tool_name = yaml_path.stem

            try:
                # Strict YAML validation - reject anything that doesn't meet schema
                from mind_swarm.tools.tool_schema import (
                    check_schema_compatibility,
                    validate_tool_yaml,
                )

                # Filter out internal discovery metadata before validation
                clean_tool_data = {
                    k: v for k, v in tool_data.items() if not k.startswith("_")
                }

                logger.debug(f"Validating YAML for tool '{tool_name}'")
                is_valid, errors = validate_tool_yaml(
                    clean_tool_data, self.runtime_paths
                )
                if not is_valid:
                    logger.error(
                        f"REJECTING tool '{tool_name}' - YAML validation failed: {yaml_path}",
                        tool_name=tool_name,
                        yaml_path=str(yaml_path),
                        errors=errors,
                    )
                    continue

                # Check schema version compatibility
                tool_version = clean_tool_data.get("schema_version")
                is_compatible, message = check_schema_compatibility(tool_version)
                if not is_compatible:
                    logger.error(
                        f"REJECTING tool '{tool_name}' - schema version incompatible: {yaml_path}",
                        tool_name=tool_name,
                        yaml_path=str(yaml_path),
                        tool_version=tool_version,
                        message=message,
                    )
                    continue

                # Require Python implementation - reject YAML-only tools
                if not tool_data.get("_has_implementation") or not tool_data.get(
                    "_python_path"
                ):
                    logger.error(
                        f"REJECTING tool '{tool_name}' - no Python implementation found: {yaml_path}",
                        tool_name=tool_name,
                        yaml_path=str(yaml_path),
                        expected_python_path=str(yaml_path.with_suffix(".py")),
                    )
                    continue

                # Load and validate Python module
                python_path = Path(tool_data["_python_path"])
                logger.debug(
                    f"Loading Python module for tool '{tool_name}' from {python_path}"
                )

                module = self._load_python_module(python_path)
                if not module:
                    logger.error(
                        f"REJECTING tool '{tool_name}' - failed to load Python module: {python_path}",
                        tool_name=tool_name,
                        python_path=str(python_path),
                    )
                    continue

                if not hasattr(module, "execute_async"):
                    logger.error(
                        f"REJECTING tool '{tool_name}' - Python module missing execute_async function: {python_path}",
                        tool_name=tool_name,
                        python_path=str(python_path),
                    )
                    continue

                # Validate execute_async is callable
                if not callable(module.execute_async):
                    logger.error(
                        f"REJECTING tool '{tool_name}' - execute_async is not callable: {python_path}",
                        tool_name=tool_name,
                        python_path=str(python_path),
                    )
                    continue

                # Create tool object from YAML + Python function (new architecture)
                tool = {
                    "name": tool_name,
                    "description": clean_tool_data["description"],
                    "parameters_schema": clean_tool_data["parameters_schema"],
                    "ai_prompt": clean_tool_data.get("ai_prompt", ""),  # Now optional
                    "examples": clean_tool_data.get("examples", []),
                    "tags": clean_tool_data.get("tags", []),
                    "tips": clean_tool_data.get("tips", []),
                    "knowledge_pack": clean_tool_data.get(
                        "knowledge_pack", None
                    ),  # New optional field
                    "execute_async": module.execute_async,  # The only Python part
                    "_source_path": tool_data["_source_path"],
                    "_python_path": tool_data["_python_path"],
                    "_schema_version": clean_tool_data.get("schema_version", "1.0.0"),
                    "_tool_set": tool_data.get(
                        "_tool_set", "general"
                    ),  # Preserve tool_set
                }

                loaded[tool_name] = tool
                logger.info(
                    "ACCEPTED tool - successfully loaded",
                    tool_name=tool_name,
                    yaml_path=str(yaml_path),
                    python_path=str(python_path),
                )

            except Exception as e:
                logger.error(
                    f"REJECTING tool '{tool_name}' - unexpected error during loading: {yaml_path}",
                    tool_name=tool_name,
                    yaml_path=str(yaml_path),
                    error=str(e),
                )

        accepted_count = len(loaded)
        total_count = len(discovered["tools"])
        rejected_count = total_count - accepted_count

        logger.warning(
            "Tool loading complete - STRICT VALIDATION MODE",
            accepted=accepted_count,
            rejected=rejected_count,
            total=total_count,
            accepted_tools=list(loaded.keys()),
        )

        return loaded

    def load_knowledge(self) -> dict[str, LoadedComponent]:
        """Load knowledge packs from runtime repository."""
        loaded = {}
        discovered = self.discover_runtime_data()

        for knowledge_data in discovered["knowledge"]:
            try:
                knowledge_id = knowledge_data.get(
                    "id", knowledge_data.get("name", "unknown")
                )

                # Validate knowledge pack
                validation = self.validator.validate_component(
                    knowledge_data, "knowledge"
                )

                if validation.valid:
                    component = LoadedComponent(
                        id=knowledge_id,
                        name=knowledge_data.get("name", knowledge_id),
                        type="knowledge",
                        data=knowledge_data,
                        path=Path(knowledge_data["_source_path"]),
                        validation=validation,
                    )

                    loaded[knowledge_id] = component
                    self.loaded_components[f"knowledge:{knowledge_id}"] = component

                    logger.debug(
                        "Knowledge pack loaded successfully",
                        knowledge_id=knowledge_id,
                        name=component.name,
                    )
                else:
                    logger.warning(
                        "Knowledge pack validation failed",
                        knowledge_id=knowledge_id,
                        errors=validation.errors,
                    )

            except Exception as e:
                logger.error(
                    "Failed to load knowledge pack",
                    knowledge_data=knowledge_data,
                    error=str(e),
                )

        logger.info(
            "Knowledge loading complete",
            loaded=len(loaded),
            total=len(discovered["knowledge"]),
        )

        return loaded

    def load_templates(self) -> dict[str, LoadedComponent]:
        """Load templates from runtime repository."""
        loaded = {}
        discovered = self.discover_runtime_data()

        for template_data in discovered["templates"]:
            try:
                template_id = template_data.get(
                    "id", template_data.get("name", "unknown")
                )

                # Validate template
                validation = self.validator.validate_component(
                    template_data, "template"
                )

                if validation.valid:
                    component = LoadedComponent(
                        id=template_id,
                        name=template_data.get("name", template_id),
                        type="template",
                        data=template_data,
                        path=Path(template_data["_source_path"]),
                        validation=validation,
                    )

                    loaded[template_id] = component
                    self.loaded_components[f"template:{template_id}"] = component

                    logger.debug(
                        "Template loaded successfully",
                        template_id=template_id,
                        name=component.name,
                    )
                else:
                    source_path = template_data.get("_source_path", "unknown")
                    # Only log detailed errors if we have them
                    if validation.errors:
                        logger.warning(
                            "Template validation failed",
                            template_id=template_id,
                            file=source_path,
                            errors=validation.errors,
                        )
                    else:
                        # For templates, validation might be overly strict
                        # since they're just .j2 files. Log at debug level.
                        logger.debug(
                            "Template validation warnings",
                            template_id=template_id,
                            file=source_path,
                            warnings=validation.warnings
                            if hasattr(validation, "warnings")
                            else [],
                        )

            except Exception as e:
                logger.error(
                    "Failed to load template", template_data=template_data, error=str(e)
                )

        logger.info(
            "Template loading complete",
            loaded=len(loaded),
            total=len(discovered["templates"]),
        )

        return loaded

    def _load_python_module(self, module_path: Path) -> Any | None:
        """Dynamically load a Python module."""
        try:
            # Create module name from path
            module_name = f"mindswarm.runtime.dynamic.{module_path.stem}"

            # Remove from sys.modules if already loaded (for hot reload)
            if module_name in sys.modules:
                logger.debug(f"Removing cached module for hot reload: {module_name}")
                del sys.modules[module_name]

            # Load module from file
            spec = importlib.util.spec_from_file_location(module_name, module_path)
            if spec and spec.loader:
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                spec.loader.exec_module(module)

                logger.debug(
                    "Python module loaded",
                    module_name=module_name,
                    path=str(module_path),
                )

                return module

        except Exception as e:
            logger.error(
                "Failed to load Python module", path=str(module_path), error=str(e)
            )

        return None

    def validate_runtime_data(self) -> dict[str, Any]:
        """Validate all loaded runtime data."""
        results: dict[str, Any] = {
            "valid": True,
            "total_components": len(self.loaded_components),
            "validation_results": {},
            "summary": {"valid": 0, "invalid": 0, "warnings": 0},
        }

        for component_key, component in self.loaded_components.items():
            if component.validation:
                results["validation_results"][component_key] = {
                    "valid": component.validation.valid,
                    "errors": component.validation.errors,
                    "warnings": component.validation.warnings,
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
            warnings=results["summary"]["warnings"],
        )

        return results

    def load_all(self) -> dict[str, Any]:
        """Load all runtime components."""
        logger.info("Loading all runtime components")

        agent_types = self.load_agent_types()
        tools = self.load_tools()  # Now returns dict[str, dict]
        knowledge = self.load_knowledge()
        templates = self.load_templates()

        results = {
            "agent_types": agent_types,
            "tools": tools,
            "knowledge": knowledge,
            "templates": templates,
        }

        total = len(agent_types) + len(tools) + len(knowledge) + len(templates)

        logger.info(
            "All runtime components loaded",
            total=total,
            agent_types=len(agent_types),
            tools=len(tools),
            knowledge=len(knowledge),
            templates=len(templates),
        )

        return results

    def get_component(self, component_key: str) -> LoadedComponent | None:
        """Get a loaded component by its key (e.g., 'agent:assistant')."""
        return self.loaded_components.get(component_key)

    def enable_hot_reload(self) -> "HotReloader":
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
            raise Mind_SwarmRuntimeError("Hot reload system not available") from e

    def disable_hot_reload(self) -> None:
        """Disable hot reload for this runtime loader."""
        if self._hot_reloader is not None:
            self._hot_reloader.stop_watching()
            self._hot_reloader = None
            logger.info("Hot reload disabled for runtime loader")

    def is_hot_reload_enabled(self) -> bool:
        """Check if hot reload is enabled."""
        return self._hot_reloader is not None and self._hot_reloader.is_watching
