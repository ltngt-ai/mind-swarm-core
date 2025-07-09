"""
Component validation infrastructure.

Validates runtime components against schemas to ensure compatibility
with core interfaces.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import jsonschema
import yaml

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ValidationResult:
    """Result of component validation."""

    valid: bool
    errors: list[str]
    warnings: list[str]
    component_type: str
    component_id: str


class ComponentValidator:
    """
    Validates runtime components against defined schemas.

    Ensures that all runtime components (agents, tools, templates, etc.)
    conform to the expected interfaces and schemas.
    """

    def __init__(self, runtime_paths: list[Path] | None = None):
        """Initialize validator with runtime paths for schema loading."""
        self.runtime_paths = runtime_paths or []
        self._schemas: dict[str, Any] = {}
        self._load_schemas()

        logger.info("Component validator initialized")

    def _load_schemas(self) -> None:
        """Load schemas from runtime repositories."""
        # Try to load schemas from runtime paths
        for runtime_path in self.runtime_paths:
            self._load_schemas_from_runtime(runtime_path)

        # Set fallback schemas if none were loaded
        if not self._schemas:
            self._set_fallback_schemas()

    def _load_schemas_from_runtime(self, runtime_path: Path) -> None:
        """Load schemas from a runtime repository."""
        # Map directory names to schema keys
        component_mappings = {
            "agent_types": "agent_type",
            "tools": "tool",
            "templates": "template",
            "knowledge_packs": "knowledge",
        }

        for dir_name, schema_key in component_mappings.items():
            schema_path = runtime_path / dir_name / "schema.yaml"
            if schema_path.exists():
                try:
                    with open(schema_path) as f:
                        schema_data = yaml.safe_load(f)

                    # Extract the JSON schema from the definition section
                    if "definition" in schema_data:
                        self._schemas[schema_key] = schema_data["definition"]
                        logger.debug(
                            f"Loaded {dir_name} schema as {schema_key} from {schema_path}"
                        )

                except Exception as e:
                    logger.warning(f"Failed to load schema from {schema_path}: {e}")

    def _set_fallback_schemas(self) -> None:
        """Set fallback schemas if none were loaded from runtime."""
        logger.info("Using fallback schemas")

        # Agent type schema (not agent instance)
        self._schemas["agent_type"] = {
            "type": "object",
            "required": ["agent_type", "description"],
            "properties": {
                "agent_type": {"type": "string", "pattern": "^[a-zA-Z0-9_-]+$"},
                "description": {"type": "string"},
                "color": {"type": "string"},
                "icon": {"type": "string"},
                "tool_sets": {"type": "array", "items": {"type": "string"}},
                "ai_config": {"type": "object"},
                "static_template": {"type": "string"},
                "dynamic_template": {"type": "string"},
                "starter_pack": {"type": "string"},
                "use_dspy_loop": {"type": "boolean", "default": False},
                "context_management": {"type": "object"},
                "metadata": {"type": "object"},
            },
        }

        # Add other fallback schemas as needed
        self._schemas["tool"] = {
            "type": "object",
            "required": ["name", "description", "parameters"],
            "properties": {
                "name": {"type": "string", "pattern": "^[a-zA-Z0-9_]+$"},
                "description": {"type": "string"},
                "parameters": {"type": "object"},
                "category": {"type": "string"},
                "version": {"type": "string"},
                "dependencies": {"type": "array", "items": {"type": "string"}},
            },
        }

        self._schemas["template"] = {
            "type": "object",
            "required": ["id", "name", "content"],
            "properties": {
                "id": {"type": "string", "pattern": "^[a-zA-Z0-9_-]+$"},
                "name": {"type": "string"},
                "description": {"type": "string"},
                "content": {"type": "string"},
                "variables": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["name", "type"],
                        "properties": {
                            "name": {"type": "string"},
                            "type": {"type": "string"},
                            "default": {},
                            "required": {"type": "boolean"},
                        },
                    },
                },
                "metadata": {"type": "object"},
            },
        }

        self._schemas["knowledge"] = {
            "type": "object",
            "required": ["id", "name", "content"],
            "properties": {
                "id": {"type": "string", "pattern": "^[a-zA-Z0-9_-]+$"},
                "name": {"type": "string"},
                "description": {"type": "string"},
                "content": {"type": "object"},
                "format": {"type": "string"},
                "version": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
            },
        }

    def validate_component(
        self, component_data: dict[str, Any], component_type: str
    ) -> ValidationResult:
        """
        Validate a component against its schema.

        Args:
            component_data: Component data to validate
            component_type: Type of component (agent, tool, etc.)

        Returns:
            ValidationResult with validation status and any errors/warnings
        """
        errors: list[str] = []
        warnings: list[str] = []

        # Get component ID for reporting
        if component_type == "agent_type":
            component_id = component_data.get("agent_type", "unknown")
        else:
            component_id = component_data.get("id") or component_data.get(
                "name", "unknown"
            )

        # Check if we have a schema for this type
        if component_type not in self._schemas:
            errors.append(f"Unknown component type: {component_type}")
            return ValidationResult(
                valid=False,
                errors=errors,
                warnings=warnings,
                component_type=component_type,
                component_id=component_id,
            )

        # Validate against schema
        schema = self._schemas[component_type]
        try:
            jsonschema.validate(component_data, schema)
            logger.debug(
                "Component validation passed",
                component_type=component_type,
                component_id=component_id,
            )
        except jsonschema.ValidationError as e:
            errors.append(f"Schema validation failed: {e.message}")
            logger.warning(
                "Component validation failed",
                component_type=component_type,
                component_id=component_id,
                error=str(e),
            )

        # Additional type-specific validation
        if component_type == "agent_type":
            self._validate_agent(component_data, errors, warnings)
        elif component_type == "tool":
            self._validate_tool(component_data, errors, warnings)
        elif component_type == "template":
            self._validate_template(component_data, errors, warnings)
        elif component_type == "knowledge":
            self._validate_knowledge(component_data, errors, warnings)

        return ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            component_type=component_type,
            component_id=component_id,
        )

    def _validate_agent(
        self, agent_data: dict[str, Any], errors: list[str], warnings: list[str]
    ) -> None:
        """Perform agent-specific validation."""
        # For agent_types, check that all fields can be loaded into AgentTypeInfo
        # This helps catch schema/dataclass mismatches

        from mind_swarm.agent.registry import AgentTypeInfo

        # Get all field names from AgentTypeInfo
        agent_type_fields = {
            field.name for field in AgentTypeInfo.__dataclass_fields__.values()
        }

        # Add special fields that are allowed in YAML but not in dataclass
        allowed_extra_fields = {
            "_source_path",
            "_component_type",
            "template_vars",
            "deny_tags",
            "name",
            "knowledge_packs",
            "wake_interval",
            "priority",
            "protected",
        }
        all_allowed_fields = agent_type_fields | allowed_extra_fields

        # Check for unknown fields
        for field in agent_data.keys():
            if field not in all_allowed_fields:
                errors.append(
                    f"Unknown field '{field}' - not defined in AgentTypeInfo dataclass. "
                    f"If this is a new field, update both AgentTypeInfo and the schema."
                )
                logger.error(f"Unknown field in agent type: {field}")
                logger.error(f"Allowed fields: {sorted(all_allowed_fields)}")

    def _validate_tool(
        self, tool_data: dict[str, Any], errors: list[str], warnings: list[str]
    ) -> None:
        """Perform tool-specific validation."""
        # Validate parameter schema
        params = tool_data.get("parameters", {})
        if "$schema" not in params:
            warnings.append("Tool parameters missing JSON Schema reference")

        # Check for implementation reference
        if "implementation" not in tool_data and "module" not in tool_data:
            errors.append("Tool missing implementation reference")

        # Validate category
        category = tool_data.get("category", "")
        valid_categories = [
            "filesystem",
            "communication",
            "analysis",
            "generation",
            "integration",
            "utility",
        ]
        if category and category not in valid_categories:
            warnings.append(f"Non-standard tool category: {category}")

    def _validate_template(
        self, template_data: dict[str, Any], errors: list[str], warnings: list[str]
    ) -> None:
        """Perform template-specific validation."""
        # Check template content
        content = template_data.get("content", "")
        if len(content) == 0:
            errors.append("Template content is empty")

        # Validate variables are used in content
        variables = template_data.get("variables", [])
        for var in variables:
            var_name = var.get("name", "")
            if var_name and f"{{{var_name}}}" not in content:
                warnings.append(
                    f"Variable '{var_name}' defined but not used in template"
                )

    def _validate_knowledge(
        self, knowledge_data: dict[str, Any], errors: list[str], warnings: list[str]
    ) -> None:
        """Perform knowledge pack validation."""
        # Check content format
        content = knowledge_data.get("content", {})
        format_type = knowledge_data.get("format", "json")

        if format_type == "json" and not isinstance(content, dict):
            errors.append("Knowledge content must be a JSON object for format 'json'")

        # Check for empty content
        if not content:
            errors.append("Knowledge pack has empty content")

    def validate_batch(
        self, components: list[dict[str, Any]], component_type: str
    ) -> dict[str, ValidationResult]:
        """
        Validate multiple components of the same type.

        Args:
            components: List of components to validate
            component_type: Type of all components

        Returns:
            Dict mapping component IDs to validation results
        """
        results = {}

        for component in components:
            if component_type == "agent_type":
                component_id = component.get("agent_type", "unknown")
            else:
                component_id = component.get("id") or component.get("name", "unknown")
            result = self.validate_component(component, component_type)
            results[component_id] = result

        # Log summary
        valid_count = sum(1 for r in results.values() if r.valid)
        total_count = len(results)

        logger.info(
            "Batch validation complete",
            component_type=component_type,
            valid=valid_count,
            total=total_count,
            invalid=total_count - valid_count,
        )

        return results

    def validate_file(self, file_path: Path, component_type: str) -> ValidationResult:
        """
        Validate a component from a file.

        Args:
            file_path: Path to component file
            component_type: Type of component

        Returns:
            ValidationResult
        """
        try:
            with open(file_path) as f:
                if file_path.suffix == ".json":
                    component_data = json.load(f)
                else:
                    # For Python files, we'd need to import and extract
                    # This is a simplified version
                    return ValidationResult(
                        valid=False,
                        errors=[f"Unsupported file type: {file_path.suffix}"],
                        warnings=[],
                        component_type=component_type,
                        component_id=str(file_path),
                    )

            return self.validate_component(component_data, component_type)

        except Exception as e:
            return ValidationResult(
                valid=False,
                errors=[f"Failed to read file: {str(e)}"],
                warnings=[],
                component_type=component_type,
                component_id=str(file_path),
            )
