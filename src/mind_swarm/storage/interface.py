"""
Storage interface definition.

This module defines the abstract storage interface that all storage backends
must implement. It provides a consistent API for storage operations regardless
of the underlying implementation.
"""

import builtins
from abc import ABC, abstractmethod
from typing import Any, TypeVar

from pydantic import BaseModel

from .core import StorageKey, StorageMetadata, StorageScope

# Type variable for generic storage operations
T = TypeVar("T", bound=BaseModel)


class IStorage(ABC):
    """
    Abstract storage interface.

    All storage backends must implement this interface to ensure consistent
    behavior across different storage implementations.
    """

    @abstractmethod
    async def get(self, key: StorageKey, model: type[T]) -> T | None:
        """
        Retrieve and deserialize item from storage.

        Args:
            key: Storage key identifying the item
            model: Pydantic model class for deserialization

        Returns:
            Deserialized model instance or None if not found

        Raises:
            StorageError: If retrieval fails
        """
        pass

    @abstractmethod
    async def put(
        self,
        key: StorageKey,
        data: T,
        agent_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> StorageMetadata:
        """
        Serialize and store item.

        Args:
            key: Storage key for the item
            data: Pydantic model instance to store
            agent_id: ID of the agent performing the operation
            metadata: Optional metadata to merge with defaults

        Returns:
            Storage metadata for the saved item

        Raises:
            StorageError: If storage fails
        """
        pass

    @abstractmethod
    async def delete(self, key: StorageKey) -> bool:
        """
        Delete item from storage.

        Args:
            key: Storage key identifying the item

        Returns:
            True if item was deleted, False if it didn't exist

        Raises:
            StorageError: If deletion fails
        """
        pass

    @abstractmethod
    async def exists(self, key: StorageKey) -> bool:
        """
        Check if item exists in storage.

        Args:
            key: Storage key to check

        Returns:
            True if item exists, False otherwise

        Raises:
            StorageError: If check fails
        """
        pass

    @abstractmethod
    async def list(
        self, scope: StorageScope, namespace: str, prefix: str | None = None
    ) -> list[StorageKey]:
        """
        List all keys in a namespace.

        Args:
            scope: Storage scope to search
            namespace: Namespace to list
            prefix: Optional key prefix filter

        Returns:
            List of storage keys matching the criteria

        Raises:
            StorageError: If listing fails
        """
        pass

    @abstractmethod
    async def get_metadata(self, key: StorageKey) -> StorageMetadata | None:
        """
        Get metadata for an item without loading the data.

        Args:
            key: Storage key identifying the item

        Returns:
            Storage metadata or None if item doesn't exist

        Raises:
            StorageError: If metadata retrieval fails
        """
        pass

    async def bulk_get(
        self, keys: builtins.list[StorageKey], model: type[T]
    ) -> dict[StorageKey, T | None]:
        """
        Retrieve multiple items at once.

        Default implementation calls get() for each key.
        Backends can override for better performance.

        Args:
            keys: List of storage keys to retrieve
            model: Pydantic model class for deserialization

        Returns:
            Dictionary mapping keys to values (None if not found)
        """
        results = {}
        for key in keys:
            results[key] = await self.get(key, model)
        return results

    async def bulk_put(
        self,
        items: dict[StorageKey, T],
        agent_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[StorageKey, StorageMetadata]:
        """
        Store multiple items at once.

        Default implementation calls put() for each item.
        Backends can override for better performance.

        Args:
            items: Dictionary mapping keys to data
            agent_id: ID of the agent performing the operation
            metadata: Optional metadata to merge with defaults

        Returns:
            Dictionary mapping keys to storage metadata
        """
        results = {}
        for key, data in items.items():
            results[key] = await self.put(key, data, agent_id, metadata)
        return results

    async def query(
        self,
        scope: StorageScope,
        namespace: str,
        filters: dict[str, Any] | None = None,
        limit: int | None = None,
    ) -> builtins.list[StorageKey]:
        """
        Query items by metadata filters.

        Default implementation lists all items.
        Backends can override for filtered queries.

        Args:
            scope: Storage scope to search
            namespace: Namespace to query
            filters: Optional metadata filters
            limit: Maximum number of results

        Returns:
            List of storage keys matching the filters
        """
        # Default implementation just lists all items
        # Backends with query support can override this
        keys = await self.list(scope, namespace)
        if limit:
            keys = keys[:limit]
        return keys
