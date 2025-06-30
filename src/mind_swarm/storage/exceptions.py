"""
Storage-specific exceptions.

This module defines exceptions used throughout the storage system for
consistent error handling and reporting.
"""


class StorageError(Exception):
    """Base exception for all storage-related errors."""

    def __init__(self, message: str, cause: Exception | None = None):
        """
        Initialize storage error.

        Args:
            message: Error description
            cause: Underlying exception that caused this error
        """
        super().__init__(message)
        self.cause = cause


class StorageNotFoundError(StorageError):
    """Raised when a requested item is not found in storage."""

    def __init__(self, key: str):
        """
        Initialize not found error.

        Args:
            key: The storage key that was not found
        """
        super().__init__(f"Storage item not found: {key}")
        self.key = key


class StoragePermissionError(StorageError):
    """Raised when an agent lacks permission for a storage operation."""

    def __init__(self, agent_id: str, key: str, operation: str):
        """
        Initialize permission error.

        Args:
            agent_id: ID of the agent attempting the operation
            key: Storage key being accessed
            operation: Operation being attempted (read, write, delete)
        """
        super().__init__(f"Agent '{agent_id}' lacks permission to {operation} '{key}'")
        self.agent_id = agent_id
        self.key = key
        self.operation = operation


class StorageValidationError(StorageError):
    """Raised when data fails validation."""

    def __init__(self, message: str, field: str | None = None):
        """
        Initialize validation error.

        Args:
            message: Validation error description
            field: Optional field name that failed validation
        """
        super().__init__(message)
        self.field = field


class StorageConnectionError(StorageError):
    """Raised when unable to connect to storage backend."""

    def __init__(self, backend: str, cause: Exception | None = None):
        """
        Initialize connection error.

        Args:
            backend: Name of the storage backend
            cause: Underlying connection exception
        """
        super().__init__(f"Failed to connect to {backend} storage", cause)
        self.backend = backend


class StorageQuotaError(StorageError):
    """Raised when storage quota is exceeded."""

    def __init__(self, used: int, limit: int, scope: str):
        """
        Initialize quota error.

        Args:
            used: Current usage in bytes
            limit: Quota limit in bytes
            scope: Scope where quota was exceeded
        """
        super().__init__(f"Storage quota exceeded in {scope}: {used}/{limit} bytes")
        self.used = used
        self.limit = limit
        self.scope = scope


class StorageEncryptionError(StorageError):
    """Raised when encryption/decryption operations fail."""

    def __init__(self, operation: str, cause: Exception | None = None):
        """
        Initialize encryption error.

        Args:
            operation: Operation that failed (encrypt/decrypt)
            cause: Underlying exception
        """
        super().__init__(f"Encryption {operation} failed", cause)
        self.operation = operation
