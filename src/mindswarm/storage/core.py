"""
Core storage types and enums.

This module defines the fundamental types used throughout the storage system,
including storage scopes, keys, and metadata.
"""

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class StorageScope(str, Enum):
    """Storage access scopes."""

    SYSTEM = "system"  # Global system data (admin only)
    USER = "user"  # User-specific data
    PROJECT = "project"  # Project-specific data
    SHARED = "shared"  # Shared across projects


class StorageKey:
    """
    Fully qualified storage key with scope, namespace, and key.

    Storage keys uniquely identify items in the storage system and include
    built-in path sanitization to prevent traversal attacks.
    """

    def __init__(self, scope: StorageScope, namespace: str, key: str):
        """
        Initialize storage key.

        Args:
            scope: Storage scope (system, user, project, shared)
            namespace: Namespace within scope (e.g., "project-123/tasks")
            key: Unique key within namespace
        """
        self.scope = scope
        self.namespace = self._sanitize_path(namespace)
        self.key = self._sanitize_path(key)

    def _sanitize_path(self, path: str) -> str:
        """
        Sanitize path component to prevent traversal attacks.

        Args:
            path: Path component to sanitize

        Returns:
            Sanitized path with dangerous characters removed
        """
        # Remove any path separators and dangerous characters
        sanitized = path.replace("..", "").replace("/", "_").replace("\\", "_")
        # Remove any null bytes
        sanitized = sanitized.replace("\x00", "")
        # Trim whitespace
        return sanitized.strip()

    @property
    def uri(self) -> str:
        """Get URI representation of the key."""
        return f"{self.scope.value}://{self.namespace}/{self.key}"

    @property
    def file_path(self) -> str:
        """Get file system path for JSON backend."""
        return f"{self.scope.value}/{self.namespace}/{self.key}.json"

    def __str__(self) -> str:
        """String representation."""
        return self.uri

    def __repr__(self) -> str:
        """Developer representation."""
        return f"StorageKey(scope={self.scope.value}, namespace='{self.namespace}', key='{self.key}')"

    def __eq__(self, other: Any) -> bool:
        """Check equality with another StorageKey."""
        if not isinstance(other, StorageKey):
            return False
        return (
            self.scope == other.scope
            and self.namespace == other.namespace
            and self.key == other.key
        )

    def __hash__(self) -> int:
        """Get hash for use in sets and dicts."""
        return hash((self.scope, self.namespace, self.key))


class StorageMetadata(BaseModel):
    """Metadata for stored items."""

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    created_by: str = Field(..., description="Agent ID that created the item")
    updated_by: str = Field(..., description="Agent ID that last updated the item")
    version: int = Field(default=1, description="Version number")
    encrypted: bool = Field(default=False, description="Whether data is encrypted")
    content_type: str = Field(
        default="application/json", description="MIME type of the data"
    )
    size_bytes: int | None = Field(
        default=None, description="Size of the data in bytes"
    )
    checksum: str | None = Field(default=None, description="Data checksum")
    tags: dict[str, str] = Field(
        default_factory=dict, description="Custom metadata tags"
    )
    ttl: int | None = Field(
        default=None, description="Time to live in seconds (None = no expiry)"
    )

    def increment_version(self, agent_id: str) -> None:
        """
        Increment version and update metadata.

        Args:
            agent_id: ID of the agent making the update
        """
        self.version += 1
        self.updated_at = datetime.utcnow()
        self.updated_by = agent_id

    def is_expired(self) -> bool:
        """Check if the item has expired based on TTL."""
        if self.ttl is None:
            return False

        age_seconds = (datetime.utcnow() - self.created_at).total_seconds()
        return age_seconds > self.ttl

    class Config:
        """Pydantic configuration."""

        json_encoders = {datetime: lambda v: v.isoformat()}
