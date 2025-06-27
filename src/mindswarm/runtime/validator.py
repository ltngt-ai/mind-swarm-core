"""
Component validation infrastructure.

Validates runtime components against schemas to ensure compatibility
with core interfaces.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Type

import jsonschema
import yaml

from mindswarm.core.exceptions import ValidationError
from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ValidationResult:
    """Result of component validation."""
    valid: bool
    errors: List[str]
    warnings: List[str]
    component_type: str
    component_id: str


class ComponentValidator:
    """
    Validates runtime components against defined schemas.

    Ensures that all runtime components (agents, tools, templates, etc.)
    conform to the expected interfaces and schemas.
    """

    def __init__(self, runtime_paths: Optional[List[Path]] = None):
        """Initialize validator with runtime paths for schema loading."""
        self.runtime_paths = runtime_paths or []
        self._schemas = {}
        self._load_schemas()

        logger.info("Component validator initialized")

    def _load_schemas(self):
        """Load schemas from runtime repositories."""
        # Try to load schemas from runtime paths
        for runtime_path in self.runtime_paths:
            self._load_schemas_from_runtime(runtime_path)

        # Set fallback schemas if none were loaded
        if not self._schemas:
            self._set_fallback_schemas()

    def _load_schemas_from_runtime(self, runtime_path: Path):
        """Load schemas from a runtime repository."""
        # Map directory names to schema keys
        component_mappings = {
            "agent_types": "agent",
            "tools": "tool", 
            "templates": "template",
            "knowledge_packs": "knowledge"
        }
        
        for dir_name, schema_key in component_mappings.items():
            schema_path = runtime_path / dir_name / "schema.yaml"
            if schema_path.exists():
                try:
                    with open(schema_path, 'r') as f:
                        schema_data = yaml.safe_load(f)

                    # Extract the JSON schema from the definition section
                    if 'definition' in schema_data:
                        self._schemas[schema_key] = schema_data['definition']
                        logger.debug(f"Loaded {dir_name} schema as {schema_key} from {schema_path}")

                except Exception as e:
                    logger.warning(f"Failed to load schema from {schema_path}: {e}")

    def _set_fallback_schemas(self):
        """Set fallback schemas if none were loaded from runtime."""
        logger.info("Using fallback schemas")

        # Legacy agent schema for backward compatibility
        self._schemas['agent'] = {
            "type": "object",
            "required": ["id", "name", "description", "system_prompt"],
            "properties": {
                "id": {"type": "string", "pattern": "^[a-zA-Z0-9_-]+$"},
                "name": {"type": "string"},
                "description": {"type": "string"},
                "system_prompt": {"type": "string"},
                "tools": {
                    "type": "array",
                    "items": {"type": "string"}
                },
                "metadata": {"type": "object"},
                "version": {"type": "string"},
                "dependencies": {
                    "type": "array",
                    "items": {"type": "string"}
                }
            }
        }

        # Add other fallback schemas as needed
        self._schemas['tool'] = {
            "type": "object",
            "required": ["name", "description", "parameters"],
            "properties": {
                "name": {"type": "string", "pattern": "^[a-zA-Z0-9_]+$"},
                "description": {"type": "string"},
                "parameters": {"type": "object"},
                "category": {"type": "string"},
                "version": {"type": "string"},
                "dependencies": {
                    "type": "array",
                    "items": {"type": "string"}
                }
            }
        }

        self._schemas['template'] = {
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
                            "required": {"type": "boolean"}
                        }
                    }
                },
                "metadata": {"type": "object"}
            }
        }

        self._schemas['knowledge'] = {
            "type": "object",
            "required": ["id", "name", "content"],
            "properties": {
                "id": {"type": "string", "pattern": "^[a-zA-Z0-9_-]+$"},
                "name": {"type": "string"},
                "description": {"type": "string"},
                "content": {"type": "object"},
                "format": {"type": "string"},
                "version": {"type": "string"},
                "tags": {
                    "type": "array",
                    "items": {"type": "string"}
                }
            }
        }

    def validate_component(
        self,
        component_data: Dict[str, Any],
        component_type: str
    ) -> ValidationResult:
        """
        Validate a component against its schema.

        Args:
            component_data: Component data to validate
            component_type: Type of component (agent, tool, etc.)

        Returns:
            ValidationResult with validation status and any errors/warnings
        """
        errors = []
        warnings = []

        # Get component ID for reporting
        component_id = component_data.get("id") or component_data.get("name", "unknown")

        # Check if we have a schema for this type
        if component_type not in self._schemas:
            errors.append(f"Unknown component type: {component_type}")
            return ValidationResult(
                valid=False,
                errors=errors,
                warnings=warnings,
                component_type=component_type,
                component_id=component_id
            )

        # Validate against schema
        schema = self._schemas[component_type]
        try:
            jsonschema.validate(component_data, schema)
            logger.debug(
                "Component validation passed",
                component_type=component_type,
                component_id=component_id
            )
        except jsonschema.ValidationError as e:
            errors.append(f"Schema validation failed: {e.message}")
            logger.warning(
                "Component validation failed",
                component_type=component_type,
                component_id=component_id,
                error=str(e)
            )

        # Additional type-specific validation
        if component_type == "agent":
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
            component_id=component_id
        )

    def _validate_agent(
        self,
        agent_data: Dict[str, Any],
        errors: List[str],
        warnings: List[str]
    ) -> None:
        """Perform agent-specific validation."""
        # Check system prompt length
        system_prompt = agent_data.get("system_prompt", "")
        if len(system_prompt) < 50:
            warnings.append("System prompt is very short, agent may not function properly")

        # Check tool references
        tools = agent_data.get("tools", [])
        if len(tools) == 0:
            warnings.append("Agent has no tools configured")

        # Check for required metadata
        metadata = agent_data.get("metadata", {})
        if "author" not in metadata:
            warnings.append("Agent metadata missing 'author' field")

    def _validate_tool(
        self,
        tool_data: Dict[str, Any],
        errors: List[str],
        warnings: List[str]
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
            "filesystem", "communication", "analysis",
            "generation", "integration", "utility"
        ]
        if category and category not in valid_categories:
            warnings.append(f"Non-standard tool category: {category}")

    def _validate_template(
        self,
        template_data: Dict[str, Any],
        errors: List[str],
        warnings: List[str]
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
                warnings.append(f"Variable '{var_name}' defined but not used in template")

    def _validate_knowledge(
        self,
        knowledge_data: Dict[str, Any],
        errors: List[str],
        warnings: List[str]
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
        self,
        components: List[Dict[str, Any]],
        component_type: str
    ) -> Dict[str, ValidationResult]:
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
            invalid=total_count - valid_count
        )

        return results

    def validate_file(
        self,
        file_path: Path,
        component_type: str
    ) -> ValidationResult:
        """
        Validate a component from a file.

        Args:
            file_path: Path to component file
            component_type: Type of component

        Returns:
            ValidationResult
        """
        try:
            with open(file_path, 'r') as f:
                if file_path.suffix == '.json':
                    component_data = json.load(f)
                else:
                    # For Python files, we'd need to import and extract
                    # This is a simplified version
                    return ValidationResult(
                        valid=False,
                        errors=[f"Unsupported file type: {file_path.suffix}"],
                        warnings=[],
                        component_type=component_type,
                        component_id=str(file_path)
                    )

            return self.validate_component(component_data, component_type)

        except Exception as e:
            return ValidationResult(
                valid=False,
                errors=[f"Failed to read file: {str(e)}"],
                warnings=[],
                component_type=component_type,
                component_id=str(file_path)
            )
