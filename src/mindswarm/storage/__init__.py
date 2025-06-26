"""
MindSwarm Storage Infrastructure.

This module provides storage abstractions for persisting
data in MindSwarm.
"""

from .base import BaseStorage, StorageError
from .json_storage import JSONStorage

__all__ = [
    "BaseStorage",
    "StorageError",
    "JSONStorage",
]