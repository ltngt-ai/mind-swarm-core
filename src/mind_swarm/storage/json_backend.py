"""
Enhanced JSON storage backend.

This module provides a file-based JSON storage backend with features like
atomic writes, metadata storage, versioning, and concurrent access control.
"""

import asyncio
import builtins
import hashlib
import json
from pathlib import Path
from typing import Any, TypeVar

import aiofiles  # type: ignore[import-untyped]
from pydantic import BaseModel

from ..core.logging import get_logger
from .core import StorageKey, StorageMetadata, StorageScope
from .exceptions import StorageError, StorageNotFoundError, StorageValidationError
from .interface import IStorage

T = TypeVar("T", bound=BaseModel)
logger = get_logger(__name__)


class EnhancedJSONStorage(IStorage):
    """
    Enhanced JSON storage backend with metadata and versioning.

    Features:
    - Each item stored as a separate JSON file
    - Atomic writes using temporary files
    - Metadata stored in separate files
    - Async locks for concurrency control
    - Automatic versioning and checksums
    """

    def __init__(self, base_path: Path):
        """
        Initialize JSON storage backend.

        Args:
            base_path: Base directory for storage files
        """
        self.base_path = Path(base_path)
        self._locks: dict[str, asyncio.Lock] = {}
        self._init_directories()

    def _init_directories(self) -> None:
        """Create scope directories if they don't exist."""
        for scope in StorageScope:
            scope_dir = self.base_path / scope.value
            scope_dir.mkdir(parents=True, exist_ok=True)

    def _get_lock(self, key: StorageKey) -> asyncio.Lock:
        """Get or create a lock for the given key."""
        lock_key = key.uri
        if lock_key not in self._locks:
            self._locks[lock_key] = asyncio.Lock()
        return self._locks[lock_key]

    def _get_file_path(self, key: StorageKey) -> Path:
        """Get file path for a storage key."""
        return self.base_path / key.file_path

    def _get_metadata_path(self, key: StorageKey) -> Path:
        """Get metadata file path."""
        file_path = self._get_file_path(key)
        return file_path.parent / f".{file_path.name}.meta"

    def _calculate_checksum(self, data: str) -> str:
        """Calculate SHA-256 checksum of data."""
        return hashlib.sha256(data.encode("utf-8")).hexdigest()

    async def get(self, key: StorageKey, model: type[T]) -> T | None:
        """
        Retrieve item from storage.

        Args:
            key: Storage key identifying the item
            model: Pydantic model class for deserialization

        Returns:
            Deserialized model instance or None if not found
        """
        file_path = self._get_file_path(key)

        if not file_path.exists():
            return None

        try:
            async with aiofiles.open(file_path, encoding="utf-8") as f:
                content = await f.read()

            # Validate JSON
            try:
                data = json.loads(content)
            except json.JSONDecodeError as e:
                raise StorageValidationError(f"Invalid JSON in {key.uri}: {e}") from e

            # Deserialize to model
            try:
                return model(**data)  # type: ignore[no-any-return]
            except Exception as e:
                raise StorageValidationError(
                    f"Failed to deserialize {key.uri} to {model.__name__}: {e}"
                ) from e

        except Exception as e:
            if isinstance(e, StorageValidationError | StorageNotFoundError):
                raise
            logger.error(f"Failed to load {key.uri}: {e}")
            raise StorageError(f"Failed to load {key.uri}", e) from e

    async def put(
        self,
        key: StorageKey,
        data: T,
        agent_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> StorageMetadata:
        """
        Store item with metadata.

        Args:
            key: Storage key for the item
            data: Pydantic model instance to store
            agent_id: ID of the agent performing the operation
            metadata: Optional metadata to merge with defaults

        Returns:
            Storage metadata for the saved item
        """
        file_path = self._get_file_path(key)
        meta_path = self._get_metadata_path(key)

        # Ensure directory exists
        file_path.parent.mkdir(parents=True, exist_ok=True)

        # Serialize data
        try:
            json_data = data.model_dump_json(indent=2)
        except Exception as e:
            raise StorageValidationError(
                f"Failed to serialize data for {key.uri}: {e}"
            ) from e

        # Calculate checksum and size
        checksum = self._calculate_checksum(json_data)
        size_bytes = len(json_data.encode("utf-8"))

        # Load existing metadata if it exists
        existing_meta = await self.get_metadata(key)

        # Create or update metadata
        if existing_meta:
            storage_meta = existing_meta.model_copy()
            storage_meta.increment_version(agent_id)
        else:
            storage_meta = StorageMetadata(
                created_by=agent_id, updated_by=agent_id, **(metadata or {})
            )

        # Update metadata with current values
        storage_meta.size_bytes = size_bytes
        storage_meta.checksum = checksum
        storage_meta.content_type = "application/json"

        # Write atomically with lock
        lock = self._get_lock(key)
        async with lock:
            try:
                # Write data to temp file first
                temp_file = file_path.with_suffix(".tmp")
                async with aiofiles.open(temp_file, "w", encoding="utf-8") as f:
                    await f.write(json_data)

                # Write metadata to temp file
                temp_meta = meta_path.with_suffix(".tmp")
                async with aiofiles.open(temp_meta, "w", encoding="utf-8") as f:
                    await f.write(storage_meta.model_dump_json(indent=2))

                # Atomic rename
                temp_file.rename(file_path)
                temp_meta.rename(meta_path)

                logger.debug(f"Stored {key.uri} (version {storage_meta.version})")

            except Exception as e:
                # Clean up temp files on error
                for temp_path in [temp_file, temp_meta]:
                    if temp_path.exists():
                        try:
                            temp_path.unlink()
                        except Exception:
                            pass
                raise StorageError(f"Failed to store {key.uri}", e) from e

        return storage_meta  # type: ignore[no-any-return]

    async def delete(self, key: StorageKey) -> bool:
        """
        Delete item and metadata.

        Args:
            key: Storage key identifying the item

        Returns:
            True if item was deleted, False if it didn't exist
        """
        file_path = self._get_file_path(key)
        meta_path = self._get_metadata_path(key)

        if not file_path.exists():
            return False

        lock = self._get_lock(key)
        async with lock:
            deleted = False

            try:
                if file_path.exists():
                    file_path.unlink()
                    deleted = True

                if meta_path.exists():
                    meta_path.unlink()

                # Clean up lock
                if key.uri in self._locks:
                    del self._locks[key.uri]

                if deleted:
                    logger.debug(f"Deleted {key.uri}")

            except Exception as e:
                raise StorageError(f"Failed to delete {key.uri}", e) from e

        return deleted

    async def exists(self, key: StorageKey) -> bool:
        """
        Check if item exists.

        Args:
            key: Storage key to check

        Returns:
            True if item exists, False otherwise
        """
        return self._get_file_path(key).exists()

    async def list(
        self, scope: StorageScope, namespace: str, prefix: str | None = None
    ) -> list[StorageKey]:
        """
        List all keys in namespace.

        Args:
            scope: Storage scope to search
            namespace: Namespace to list
            prefix: Optional key prefix filter

        Returns:
            List of storage keys matching the criteria
        """
        # Create a dummy key to get sanitized namespace
        dummy_key = StorageKey(scope, namespace, "dummy")
        sanitized_namespace = dummy_key.namespace

        scope_path = self.base_path / scope.value / sanitized_namespace

        if not scope_path.exists():
            return []

        keys = []
        try:
            # Find all JSON files (not metadata files)
            for file_path in scope_path.rglob("*.json"):
                # Skip metadata files
                if file_path.name.startswith("."):
                    continue

                # Extract key from relative path
                relative_path = file_path.relative_to(scope_path)
                key_name = str(relative_path.with_suffix(""))

                # Apply prefix filter if provided
                if prefix and not key_name.startswith(prefix):
                    continue

                keys.append(StorageKey(scope, namespace, key_name))

        except Exception as e:
            raise StorageError(f"Failed to list {scope.value}://{namespace}", e) from e

        return sorted(keys, key=lambda k: k.key)

    async def get_metadata(self, key: StorageKey) -> StorageMetadata | None:
        """
        Get metadata for an item without loading the data.

        Args:
            key: Storage key identifying the item

        Returns:
            Storage metadata or None if item doesn't exist
        """
        meta_path = self._get_metadata_path(key)

        if not meta_path.exists():
            return None

        try:
            async with aiofiles.open(meta_path, encoding="utf-8") as f:
                content = await f.read()

            metadata_dict = json.loads(content)
            return StorageMetadata(**metadata_dict)

        except Exception as e:
            logger.warning(f"Failed to load metadata for {key.uri}: {e}")
            return None

    async def bulk_get(
        self, keys: builtins.list[StorageKey], model: type[T]
    ) -> dict[StorageKey, T | None]:
        """
        Retrieve multiple items efficiently.

        Args:
            keys: List of storage keys to retrieve
            model: Pydantic model class for deserialization

        Returns:
            Dictionary mapping keys to values (None if not found)
        """
        results = {}

        # Group operations to reduce lock contention
        for key in keys:
            results[key] = await self.get(key, model)

        return results

    async def cleanup_expired(self) -> int:
        """
        Remove expired items based on TTL.

        Returns:
            Number of items removed
        """
        removed_count = 0

        for scope in StorageScope:
            scope_path = self.base_path / scope.value

            if not scope_path.exists():
                continue

            # Find all metadata files
            for meta_path in scope_path.rglob(".*.meta"):
                try:
                    async with aiofiles.open(meta_path, encoding="utf-8") as f:
                        content = await f.read()

                    metadata = StorageMetadata(**json.loads(content))

                    if metadata.is_expired():
                        # Extract key from metadata file path
                        data_file = meta_path.with_name(
                            meta_path.name[1:-5]
                        )  # Remove . prefix and .meta suffix

                        # Create storage key for deletion
                        relative_path = data_file.relative_to(scope_path)
                        namespace = str(relative_path.parent)
                        key_name = relative_path.stem

                        key = StorageKey(scope, namespace, key_name)

                        if await self.delete(key):
                            removed_count += 1
                            logger.info(f"Removed expired item: {key.uri}")

                except Exception as e:
                    logger.warning(f"Failed to check expiry for {meta_path}: {e}")

        return removed_count
