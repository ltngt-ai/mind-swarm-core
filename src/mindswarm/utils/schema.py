"""
Schema utilities for MindSwarm.

Provides functions for locating and loading JSON schema files.
"""

from pathlib import Path
from typing import Optional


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
    # Look for schemas in standard locations
    possible_paths = [
        Path("config/schemas") / f"{schema_name}.json",
        Path(__file__).parent.parent.parent / "config" / "schemas" / f"{schema_name}.json",
    ]
    
    for path in possible_paths:
        if path.exists():
            return path
    
    raise FileNotFoundError(f"Schema file not found: {schema_name}.json")