"""
Schema definitions for MindSwarm Core.

This module will contain Pydantic models and validation schemas
as they are migrated from mindswarm-core-private.
"""

# Placeholder schemas for basic functionality
from typing import Dict, Any

# These will be properly implemented during Phase 1.3 migration
session: Dict[str, Any] = {}
task: Dict[str, Any] = {}

__all__ = ["session", "task"]