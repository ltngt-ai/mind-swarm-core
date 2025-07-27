"""
Storage service with access control and caching.

This module provides the main storage service that wraps storage backends
with additional features like caching, access control, and audit logging.
"""

import asyncio
from typing import Any, TypeVar

from pydantic import BaseModel

from ..core.logging import get_logger
from .core import StorageKey, StorageMetadata, StorageScope
from .exceptions import StoragePermissionError, StorageQuotaError
from .interface import IStorage
from .permissions import (
    StoragePermission,
    check_storage_permission,
    check_storage_quota,
)

T = TypeVar("T", bound=BaseModel)
logger = get_logger(__name__)


class StorageService:
    """
    Storage service with access control and caching.

    This service wraps storage backends to provide:
    - Access control based on agent permissions
    - In-memory caching for performance
    - Quota enforcement
    - Audit logging
    - Error handling and retries
    """

    def __init__(self, backend: IStorage, enable_cache: bool = True):
        """
        Initialize storage service.

        Args:
            backend: Storage backend implementation
            enable_cache: Whether to enable in-memory caching
        """
        self.backend = backend
        self.enable_cache = enable_cache
        self._cache: dict[str, Any] = {} if enable_cache else {}
        self._cache_locks: dict[str, asyncio.Lock] = {}

    def _get_cache_key(self, key: StorageKey) -> str:
        """Get cache key for a storage key."""
        return key.uri

    def _get_cache_lock(self, cache_key: str) -> asyncio.Lock:
        """Get or create a lock for cache operations."""
        if cache_key not in self._cache_locks:
            self._cache_locks[cache_key] = asyncio.Lock()
        return self._cache_locks[cache_key]

    async def get(self, key: StorageKey, model: type[T], agent_id: str) -> T | None:
        """
        Get item with permission check and caching.

        Args:
            key: Storage key identifying the item
            model: Pydantic model class for deserialization
            agent_id: ID of the agent requesting access

        Returns:
            Deserialized model instance or None if not found

        Raises:
            StoragePermissionError: If agent lacks read permission
        """
        # Check permissions
        if not await check_storage_permission(agent_id, key, StoragePermission.READ):
            raise StoragePermissionError(agent_id, key.uri, "read")

        # Check cache first
        cache_key = self._get_cache_key(key)
        if self.enable_cache and cache_key in self._cache:
            logger.debug(f"Cache hit for {key.uri}")
            cached_item = self._cache[cache_key]
            return cached_item if isinstance(cached_item, model) else None

        # Load from backend
        try:
            item = await self.backend.get(key, model)

            # Cache if found
            if item and self.enable_cache:
                async with self._get_cache_lock(cache_key):
                    self._cache[cache_key] = item

            await self._audit_log("get", key, agent_id, success=item is not None)
            return item

        except Exception as e:
            await self._audit_log("get", key, agent_id, success=False, error=str(e))
            raise

    async def put(
        self,
        key: StorageKey,
        data: T,
        agent_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> StorageMetadata:
        """
        Store item with permission check and quota enforcement.

        Args:
            key: Storage key for the item
            data: Pydantic model instance to store
            agent_id: ID of the agent performing the operation
            metadata: Optional metadata to merge with defaults

        Returns:
            Storage metadata for the saved item

        Raises:
            StoragePermissionError: If agent lacks write permission
            StorageQuotaError: If operation would exceed quota
        """
        # Check permissions
        if not await check_storage_permission(agent_id, key, StoragePermission.WRITE):
            raise StoragePermissionError(agent_id, key.uri, "write")

        # Estimate size for quota check
        try:
            estimated_size = len(data.model_dump_json().encode("utf-8"))
        except Exception:
            estimated_size = 1024  # Fallback estimate

        # Check quota
        if not await check_storage_quota(key.scope, key.namespace, estimated_size):
            used = 0  # TODO: Calculate actual usage
            limit = 0  # TODO: Get actual limit
            raise StorageQuotaError(used, limit, f"{key.scope.value}://{key.namespace}")

        try:
            # Store in backend
            storage_meta = await self.backend.put(key, data, agent_id, metadata)

            # Update cache
            cache_key = self._get_cache_key(key)
            if self.enable_cache:
                async with self._get_cache_lock(cache_key):
                    self._cache[cache_key] = data

            await self._audit_log(
                "put", key, agent_id, success=True, metadata=storage_meta
            )
            return storage_meta

        except Exception as e:
            await self._audit_log("put", key, agent_id, success=False, error=str(e))
            raise

    async def delete(self, key: StorageKey, agent_id: str) -> bool:
        """
        Delete item with permission check.

        Args:
            key: Storage key identifying the item
            agent_id: ID of the agent performing the operation

        Returns:
            True if item was deleted, False if it didn't exist

        Raises:
            StoragePermissionError: If agent lacks delete permission
        """
        # Check permissions
        if not await check_storage_permission(agent_id, key, StoragePermission.DELETE):
            raise StoragePermissionError(agent_id, key.uri, "delete")

        try:
            # Delete from backend
            deleted = await self.backend.delete(key)

            # Remove from cache
            cache_key = self._get_cache_key(key)
            if self.enable_cache and cache_key in self._cache:
                async with self._get_cache_lock(cache_key):
                    if cache_key in self._cache:
                        del self._cache[cache_key]

            # Clean up cache lock
            if cache_key in self._cache_locks:
                del self._cache_locks[cache_key]

            await self._audit_log("delete", key, agent_id, success=deleted)
            return deleted

        except Exception as e:
            await self._audit_log("delete", key, agent_id, success=False, error=str(e))
            raise

    async def exists(self, key: StorageKey, agent_id: str) -> bool:
        """
        Check if item exists with permission check.

        Args:
            key: Storage key to check
            agent_id: ID of the agent requesting access

        Returns:
            True if item exists and agent can read it, False otherwise
        """
        # Check permissions
        if not await check_storage_permission(agent_id, key, StoragePermission.READ):
            return False  # Act as if item doesn't exist if no read permission

        try:
            exists = await self.backend.exists(key)
            await self._audit_log("exists", key, agent_id, success=True)
            return exists

        except Exception as e:
            await self._audit_log("exists", key, agent_id, success=False, error=str(e))
            raise

    async def list(
        self,
        scope: StorageScope,
        namespace: str,
        agent_id: str,
        prefix: str | None = None,
    ) -> list[StorageKey]:
        """
        List items in namespace with permission filtering.

        Args:
            scope: Storage scope to search
            namespace: Namespace to list
            agent_id: ID of the agent requesting access
            prefix: Optional key prefix filter

        Returns:
            List of storage keys the agent can access
        """
        try:
            # Get all keys from backend
            all_keys = await self.backend.list(scope, namespace, prefix)

            # Filter by permissions
            accessible_keys = []
            for key in all_keys:
                if await check_storage_permission(
                    agent_id, key, StoragePermission.READ
                ):
                    accessible_keys.append(key)

            await self._audit_log(
                "list",
                StorageKey(scope, namespace, "*"),
                agent_id,
                success=True,
                metadata={"count": len(accessible_keys)},
            )

            return accessible_keys

        except Exception as e:
            await self._audit_log(
                "list",
                StorageKey(scope, namespace, "*"),
                agent_id,
                success=False,
                error=str(e),
            )
            raise

    async def get_metadata(
        self, key: StorageKey, agent_id: str
    ) -> StorageMetadata | None:
        """
        Get metadata with permission check.

        Args:
            key: Storage key identifying the item
            agent_id: ID of the agent requesting access

        Returns:
            Storage metadata or None if not found/no access
        """
        # Check permissions
        if not await check_storage_permission(agent_id, key, StoragePermission.READ):
            return None

        try:
            metadata = await self.backend.get_metadata(key)
            await self._audit_log(
                "get_metadata", key, agent_id, success=metadata is not None
            )
            return metadata

        except Exception as e:
            await self._audit_log(
                "get_metadata", key, agent_id, success=False, error=str(e)
            )
            raise

    async def clear_cache(self, pattern: str | None = None) -> int:
        """
        Clear cache entries.

        Args:
            pattern: Optional pattern to match cache keys (None = clear all)

        Returns:
            Number of entries cleared
        """
        if not self.enable_cache:
            return 0

        if pattern is None:
            # Clear all
            count = len(self._cache)
            self._cache.clear()
            self._cache_locks.clear()
            logger.info(f"Cleared entire storage cache ({count} entries)")
            return count
        else:
            # Clear matching entries
            to_remove = [key for key in self._cache.keys() if pattern in key]
            for key in to_remove:
                del self._cache[key]
                if key in self._cache_locks:
                    del self._cache_locks[key]
            logger.info(f"Cleared {len(to_remove)} cache entries matching '{pattern}'")
            return len(to_remove)

    async def get_cache_stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        if not self.enable_cache:
            return {"enabled": False}

        return {
            "enabled": True,
            "entries": len(self._cache),
            "locks": len(self._cache_locks),
        }

    async def _audit_log(
        self,
        operation: str,
        key: StorageKey,
        agent_id: str,
        success: bool,
        error: str | None = None,
        metadata: Any | None = None,
    ) -> None:
        """
        Log storage operations for audit trail.

        Args:
            operation: Operation performed
            key: Storage key involved
            agent_id: Agent performing operation
            success: Whether operation succeeded
            error: Error message if failed
            metadata: Additional metadata
        """
        # TODO: Implement proper audit logging to storage or external system
        log_entry = {
            "operation": operation,
            "key": key.uri,
            "agent_id": agent_id,
            "success": success,
        }

        if error:
            log_entry["error"] = error
        if metadata:
            log_entry["metadata"] = metadata

        if success:
            logger.debug(f"Storage audit: {operation} {key.uri} by {agent_id}")
        else:
            logger.warning(
                f"Storage audit: FAILED {operation} {key.uri} by {agent_id}: {error}"
            )
