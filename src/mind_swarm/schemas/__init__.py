"""
Mind-Swarm Core Schemas.

This module provides core data schemas that define
the structure of data used throughout Mind-Swarm.
"""

from .base import BaseSchema
from .session import Session

__all__ = [
    "BaseSchema",
    "Session",
]
