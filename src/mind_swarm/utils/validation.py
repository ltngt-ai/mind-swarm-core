"""
JSON schema validation utilities for Mind-Swarm.

This module provides functions for validating data against JSON schemas.
"""

import json
from pathlib import Path
from typing import Any

from jsonschema import ValidationError as JsonSchemaValidationError
from jsonschema import validate

from mind_swarm.core.exceptions import Mind_SwarmError
from mind_swarm.core.logging import get_logger
from mind_swarm.utils.schema import get_schema_path

logger = get_logger(__name__)


class ValidationError(Mind_SwarmError):
    """Raised when validation fails."""

    pass


class SchemaError(Mind_SwarmError):
    """Raised when there's an issue with the schema itself."""

    pass


def load_schema(schema_path: Path) -> dict[str, Any]:
    """
    Load a JSON schema from file.

    Args:
        schema_path: Path to the schema file

    Returns:
        Parsed schema dictionary

    Raises:
        SchemaError: If schema cannot be loaded or parsed
    """
    try:
        with open(schema_path, encoding="utf-8") as f:
            schema: dict[str, Any] = json.load(f)
            logger.debug(f"Loaded schema from: {schema_path}")
            return schema
    except FileNotFoundError as e:
        raise SchemaError(f"Schema file not found: {schema_path}") from e
    except json.JSONDecodeError as e:
        raise SchemaError(f"Invalid JSON in schema file {schema_path}: {e}") from e
    except Exception as e:
        raise SchemaError(f"Error loading schema from {schema_path}: {e}") from e


def validate_data(data: dict[str, Any], schema: dict[str, Any]) -> None:
    """
    Validate data against a JSON schema.

    Args:
        data: Data to validate
        schema: JSON schema dictionary

    Raises:
        ValidationError: If validation fails
    """
    try:
        validate(instance=data, schema=schema)
        logger.debug("Data validation successful")
    except JsonSchemaValidationError as e:
        logger.warning(f"Data validation failed: {e.message}")
        raise ValidationError(f"Validation failed: {e.message}") from e
    except Exception as e:
        logger.error(f"Unexpected error during validation: {e}")
        raise ValidationError(f"Unexpected validation error: {e}") from e


def validate_against_schema(
    data: dict[str, Any], schema_name: str
) -> tuple[bool, str | None]:
    """
    Validate data against a named schema.

    This function provides backward compatibility with the old validation API.

    Args:
        data: Data to validate
        schema_name: Name of the schema file (with or without .json extension)

    Returns:
        Tuple of (is_valid, error_message)
        - is_valid: True if validation passes
        - error_message: Error message if validation fails, None otherwise
    """
    try:
        # Remove .json extension if present
        clean_name = schema_name.replace(".json", "")

        # Get schema path
        schema_path = get_schema_path(clean_name)

        # Load schema
        schema = load_schema(schema_path)

        # Validate data
        validate_data(data, schema)

        return (True, None)

    except (SchemaError, ValidationError) as e:
        return (False, str(e))
    except Exception as e:
        logger.error(f"Unexpected error in validate_against_schema: {e}")
        return (False, f"Unexpected error: {e}")


def validate_required_fields(data: dict[str, Any], required_fields: list[str]) -> None:
    """
    Validate that required fields exist in data.

    Args:
        data: Data dictionary to validate
        required_fields: List of required field names (supports nested paths)

    Raises:
        ValidationError: If any required field is missing
    """
    for field_path in required_fields:
        parts = field_path.split(".")
        current = data

        for i, part in enumerate(parts):
            if not isinstance(current, dict) or part not in current:
                path_so_far = ".".join(parts[: i + 1])
                raise ValidationError(f"Missing required field: {path_so_far}")
            current = current[part]

    logger.debug(f"All required fields present: {required_fields}")


def validate_type(value: Any, expected_type: type, field_name: str) -> None:
    """
    Validate that a value has the expected type.

    Args:
        value: Value to check
        expected_type: Expected type or tuple of types
        field_name: Field name for error messages

    Raises:
        ValidationError: If type doesn't match
    """
    if not isinstance(value, expected_type):
        actual_type = type(value).__name__
        expected = (
            expected_type.__name__
            if hasattr(expected_type, "__name__")
            else str(expected_type)
        )
        raise ValidationError(
            f"Field '{field_name}' must be of type {expected}, got {actual_type}"
        )
