"""
Tool schema definition and validation.

Loads external schema.yaml and validates tool definitions against it.
"""

import os
from pathlib import Path
from typing import Any

import yaml

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)

# Supported schema versions - add new versions here
SUPPORTED_SCHEMA_VERSIONS = ["1.0.0"]
CURRENT_SCHEMA_VERSION = "1.0.0"

# Cache for loaded schemas
_schema_cache: dict[str, dict[str, Any]] = {}


def _load_schema_file(
    schema_version: str, runtime_paths: list[Path] | None = None
) -> dict[str, Any]:
    """Load schema file for given version."""
    if schema_version in _schema_cache:
        return _schema_cache[schema_version]

    # Use provided runtime paths or try to find them
    if not runtime_paths:
        runtime_paths = []

        # Use PathManager to get runtime paths
        try:
            from mind_swarm.services.path_manager import get_path_manager

            path_manager = get_path_manager()
            runtime_paths = path_manager.get_runtime_paths()
        except Exception:
            # Fallback: Try to get runtime paths from environment or default location
            if "MIND_SWARM_RUNTIME_PATH" in os.environ:
                runtime_paths = [Path(os.environ["MIND_SWARM_RUNTIME_PATH"])]
            else:
                # Default runtime path relative to this file
                default_runtime = (
                    Path(__file__).parent.parent.parent.parent.parent
                    / "mind-swarm-runtime"
                )
                if default_runtime.exists():
                    runtime_paths = [default_runtime]

    for runtime_path in runtime_paths:
        # Use correct tools path structure (mbrain_modules/tools, not just tools)
        schema_file = runtime_path / "mbrain_modules" / "tools" / "schema.yaml"
        if schema_file.exists():
            try:
                with open(schema_file) as f:
                    schema = yaml.safe_load(f)

                # Validate this is the right version
                file_version = (
                    schema.get("properties", {}).get("schema_version", {}).get("const")
                )
                if file_version == schema_version:
                    _schema_cache[schema_version] = schema
                    logger.debug(
                        f"Loaded tool schema v{schema_version} from {schema_file}"
                    )
                    return dict(schema)
                else:
                    logger.warning(
                        f"Schema file {schema_file} has version {file_version}, expected {schema_version}"
                    )

            except Exception as e:
                logger.error(f"Failed to load schema from {schema_file}: {e}")

    raise FileNotFoundError(
        f"Could not find schema.yaml for version {schema_version} in runtime paths: {runtime_paths}"
    )


def get_tool_schema(
    schema_version: str = CURRENT_SCHEMA_VERSION,
    runtime_paths: list[Path] | None = None,
) -> dict[str, Any]:
    """Get the tool schema for the specified version."""
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise ValueError(
            f"Unsupported schema version {schema_version}. Supported: {SUPPORTED_SCHEMA_VERSIONS}"
        )

    return _load_schema_file(schema_version, runtime_paths)


def validate_tool_yaml(
    tool_data: dict[str, Any], runtime_paths: list[Path] | None = None
) -> tuple[bool, list[str]]:
    """
    Validate tool YAML data against external schema.

    Args:
        tool_data: The loaded YAML data
        runtime_paths: List of runtime paths to search for schema files

    Returns:
        Tuple of (is_valid, list_of_errors)
    """
    try:
        # Import jsonschema at the top of try block to ensure it's in scope
        import jsonschema
    except ImportError:
        return False, ["jsonschema library not available for validation"]

    try:
        # First check if tool specifies a schema version
        tool_version = tool_data.get("schema_version", CURRENT_SCHEMA_VERSION)

        # Check if we support this version
        if tool_version not in SUPPORTED_SCHEMA_VERSIONS:
            return False, [
                f"Unsupported schema version: {tool_version}. Supported versions: {SUPPORTED_SCHEMA_VERSIONS}"
            ]

        # Load the appropriate schema
        schema = get_tool_schema(tool_version, runtime_paths)

        # Validate against schema
        jsonschema.validate(tool_data, schema)
        return True, []

    except jsonschema.ValidationError as e:
        return False, [f"Schema validation failed: {e.message}"]
    except FileNotFoundError as e:
        return False, [f"Schema file not found: {e}"]
    except Exception as e:
        return False, [f"Validation error: {e}"]


def check_schema_compatibility(tool_version: str | None) -> tuple[bool, str]:
    """
    Check if a tool's schema version is compatible.

    Args:
        tool_version: The tool's schema version (or None)

    Returns:
        Tuple of (is_compatible, message)
    """
    if not tool_version:
        # Default to current version if not specified
        return (
            True,
            f"No version specified, assuming current ({CURRENT_SCHEMA_VERSION})",
        )

    if tool_version in SUPPORTED_SCHEMA_VERSIONS:
        return True, f"Version {tool_version} is supported"

    return (
        False,
        f"Version {tool_version} not supported. Supported versions: {SUPPORTED_SCHEMA_VERSIONS}",
    )


def get_supported_versions() -> list[str]:
    """Get list of supported schema versions."""
    return SUPPORTED_SCHEMA_VERSIONS.copy()


def get_current_version() -> str:
    """Get the current schema version."""
    return CURRENT_SCHEMA_VERSION
