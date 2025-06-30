"""
MindSwarm storage system.

This package provides a unified storage interface for the MindSwarm platform,
supporting multiple backends and providing features like encryption, versioning,
and access control.
"""

from .core import StorageKey, StorageMetadata, StorageScope
from .encryption import EncryptedData, EncryptionService, decrypt_secret, encrypt_secret
from .exceptions import (
    StorageConnectionError,
    StorageEncryptionError,
    StorageError,
    StorageNotFoundError,
    StoragePermissionError,
    StorageQuotaError,
    StorageValidationError,
)
from .interface import IStorage
from .json_backend import EnhancedJSONStorage
from .service import StorageService

__all__ = [
    # Core types
    "StorageKey",
    "StorageMetadata",
    "StorageScope",
    # Encryption
    "EncryptedData",
    "EncryptionService",
    "encrypt_secret",
    "decrypt_secret",
    # Interface
    "IStorage",
    # Implementations
    "EnhancedJSONStorage",
    "StorageService",
    # Exceptions
    "StorageError",
    "StorageNotFoundError",
    "StoragePermissionError",
    "StorageValidationError",
    "StorageConnectionError",
    "StorageQuotaError",
    "StorageEncryptionError",
]
