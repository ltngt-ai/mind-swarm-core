"""
mindswarm.utils - Utility functions and helpers

This package contains utility modules:
- workspace: Workspace detection and management
- validation: JSON schema validation
- datetime_utils: Timestamp and UUID utilities
- path: Path management utilities
- helpers: General helper functions
"""

# DateTime utilities
from .datetime_utils import (
    DateTimeError,
    epoch_to_timestamp,
    format_timestamp,
    generate_uuid,
    parse_timestamp,
    timestamp_to_epoch,
    utc_now,
)

# Helper utilities
from .helpers import (
    build_ascii_directory_tree,
    calculate_sha256,
    load_json_from_file,
    save_json_to_file,
)

# Path management
from .path import PathError, PathManager

# Project utilities
from .project_utils import (
    ProjectError,
    ProjectNotFoundError,
    create_project,
    find_project,
)

# Validation utilities
from .validation import (
    SchemaError,
    ValidationError,
    load_schema,
    validate_against_schema,
    validate_data,
    validate_required_fields,
    validate_type,
)

__all__ = [
    # Path
    "PathManager",
    "PathError",
    # Project
    "find_project",
    "create_project",
    "ProjectError",
    "ProjectNotFoundError",
    # Validation
    "load_schema",
    "validate_data",
    "validate_against_schema",
    "validate_required_fields",
    "validate_type",
    "ValidationError",
    "SchemaError",
    # DateTime
    "generate_uuid",
    "format_timestamp",
    "parse_timestamp",
    "utc_now",
    "timestamp_to_epoch",
    "epoch_to_timestamp",
    "DateTimeError",
    # Helpers
    "calculate_sha256",
    "save_json_to_file",
    "load_json_from_file",
    "build_ascii_directory_tree",
]
