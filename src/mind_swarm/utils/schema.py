"""
Schema utilities for Mind-Swarm.

Provides functions for locating and loading JSON schema files.
"""

from pathlib import Path


def get_schema_path(schema_name: str) -> Path:
    """
    Get the path to a JSON schema file.

    Args:
        schema_name: Name of the schema (without .json extension)

    Returns:
        Path to the schema file

    Raises:
        FileNotFoundError: If schema file not found
    """
    # Look for schemas using PathManager first, then fallback locations
    possible_paths = []

    # Use PathManager for consistent schema path resolution
    try:
        from mind_swarm.services.path_manager import get_path_manager

        path_manager = get_path_manager()
        possible_paths.append(path_manager.get_schema_file(schema_name))
    except Exception:
        pass

    # Fallback locations if PathManager not available
    possible_paths.extend(
        [
            Path("config/schemas") / f"{schema_name}.json",
            Path(__file__).parent.parent.parent
            / "config"
            / "schemas"
            / f"{schema_name}.json",
        ]
    )

    for path in possible_paths:
        if path.exists():
            return path

    raise FileNotFoundError(f"Schema file not found: {schema_name}.json")
