"""
JSON schema validation utilities for MindSwarm.

This module provides functions for validating data against JSON schemas.
"""
import json
from pathlib import Path
from typing import Tuple, Optional, Dict, Any

from jsonschema import validate, ValidationError as JsonSchemaValidationError

from mindswarm.utils.schema import get_schema_path
from mindswarm.core.exceptions import MindSwarmError
from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


class ValidationError(MindSwarmError):
    """Raised when validation fails."""
    pass


class SchemaError(MindSwarmError):
    """Raised when there's an issue with the schema itself."""
    pass


def load_schema(schema_path: Path) -> Dict[str, Any]:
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
        with open(schema_path, 'r', encoding='utf-8') as f:
            schema = json.load(f)
            logger.debug(f"Loaded schema from: {schema_path}")
            return schema
    except FileNotFoundError:
        raise SchemaError(f"Schema file not found: {schema_path}")
    except json.JSONDecodeError as e:
        raise SchemaError(f"Invalid JSON in schema file {schema_path}: {e}")
    except Exception as e:
        raise SchemaError(f"Error loading schema from {schema_path}: {e}")


def validate_data(data: Dict[str, Any], schema: Dict[str, Any]) -> None:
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
    data: Dict[str, Any], 
    schema_name: str
) -> Tuple[bool, Optional[str]]:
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
        clean_name = schema_name.replace('.json', '')
        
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


def validate_required_fields(
    data: Dict[str, Any], 
    required_fields: list[str]
) -> None:
    """
    Validate that required fields exist in data.
    
    Args:
        data: Data dictionary to validate
        required_fields: List of required field names (supports nested paths)
        
    Raises:
        ValidationError: If any required field is missing
    """
    for field_path in required_fields:
        parts = field_path.split('.')
        current = data
        
        for i, part in enumerate(parts):
            if not isinstance(current, dict) or part not in current:
                path_so_far = '.'.join(parts[:i+1])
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
        expected = expected_type.__name__ if hasattr(expected_type, '__name__') else str(expected_type)
        raise ValidationError(
            f"Field '{field_name}' must be of type {expected}, got {actual_type}"
        )