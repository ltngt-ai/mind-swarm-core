"""
SQLite storage backend for better performance and concurrent access.

This module provides a SQLite-based storage backend that offers better performance
than file-based storage, especially for querying and concurrent access scenarios.
"""

import builtins
import json
from datetime import datetime
from pathlib import Path
from typing import Any, TypeVar

import aiosqlite
from pydantic import BaseModel

from ..core.logging import get_logger
from .core import StorageKey, StorageMetadata, StorageScope
from .exceptions import StorageError
from .interface import IStorage

T = TypeVar("T", bound=BaseModel)
logger = get_logger(__name__)


class SQLiteStorage(IStorage):
    """
    SQLite storage backend with better performance and concurrency.

    Features:
    - Full ACID compliance through SQLite transactions
    - Better concurrent access than file-based storage
    - Efficient querying with SQL
    - Automatic indexing for common access patterns
    - Metadata stored in separate table for efficiency
    """

    def __init__(self, db_path: Path | str):
        """
        Initialize SQLite storage backend.

        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    async def _init_database(self) -> None:
        """Initialize database schema if it doesn't exist."""
        async with aiosqlite.connect(str(self.db_path)) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS storage_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scope TEXT NOT NULL,
                    namespace TEXT NOT NULL,
                    key TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    content_type TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    UNIQUE(scope, namespace, key)
                )
            """
            )

            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS storage_metadata (
                    item_id INTEGER PRIMARY KEY,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_by TEXT NOT NULL,
                    updated_by TEXT,
                    custom_metadata TEXT, -- JSON
                    FOREIGN KEY(item_id) REFERENCES storage_items(id) ON DELETE CASCADE
                )
            """
            )

            # Create indexes for common queries
            await db.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_storage_scope_namespace
                ON storage_items(scope, namespace)
            """
            )

            await db.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_storage_scope_namespace_key
                ON storage_items(scope, namespace, key)
            """
            )

            await db.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_storage_created_at
                ON storage_items(created_at)
            """
            )

            await db.commit()

    async def _ensure_db_initialized(self) -> None:
        """Ensure database is initialized before operations."""
        if not hasattr(self, "_db_initialized"):
            await self._init_database()
            self._db_initialized = True

    def _calculate_hash(self, data: str) -> str:
        """Calculate SHA256 hash of data."""
        import hashlib

        return hashlib.sha256(data.encode("utf-8")).hexdigest()

    async def get(self, key: StorageKey, model: type[T]) -> T | None:
        """
        Retrieve and deserialize item from storage.

        Args:
            key: Storage key identifying the item
            model: Pydantic model class for deserialization

        Returns:
            Deserialized model instance or None if not found
        """
        await self._ensure_db_initialized()

        try:
            async with aiosqlite.connect(str(self.db_path)) as db:
                cursor = await db.execute(
                    """
                    SELECT data_json FROM storage_items
                    WHERE scope = ? AND namespace = ? AND key = ?
                """,
                    (key.scope.value, key.namespace, key.key),
                )

                row = await cursor.fetchone()
                if not row:
                    return None

                data_json = row[0]
                data_dict = json.loads(data_json)
                result: T = model.model_validate(data_dict)
                return result

        except Exception as e:
            logger.error(f"Failed to retrieve item {key}: {e}")
            raise StorageError(f"Failed to retrieve item: {e}") from e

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
        """
        await self._ensure_db_initialized()

        try:
            # Serialize data
            data_json = data.model_dump_json()
            content_hash = self._calculate_hash(data_json)
            now = datetime.utcnow().timestamp()

            # Prepare custom metadata
            custom_metadata_json = json.dumps(metadata or {})

            async with aiosqlite.connect(str(self.db_path)) as db:
                # Check if item exists
                cursor = await db.execute(
                    """
                    SELECT id, version FROM storage_items si
                    LEFT JOIN storage_metadata sm ON si.id = sm.item_id
                    WHERE scope = ? AND namespace = ? AND key = ?
                """,
                    (key.scope.value, key.namespace, key.key),
                )

                existing = await cursor.fetchone()

                if existing:
                    # Update existing item
                    item_id, current_version = existing
                    new_version = (current_version or 1) + 1

                    await db.execute(
                        """
                        UPDATE storage_items
                        SET data_json = ?, content_hash = ?, updated_at = ?
                        WHERE id = ?
                    """,
                        (data_json, content_hash, now, item_id),
                    )

                    await db.execute(
                        """
                        UPDATE storage_metadata
                        SET version = ?, updated_by = ?, custom_metadata = ?
                        WHERE item_id = ?
                    """,
                        (new_version, agent_id, custom_metadata_json, item_id),
                    )

                else:
                    # Insert new item
                    cursor = await db.execute(
                        """
                        INSERT INTO storage_items
                        (scope, namespace, key, data_json, content_type, content_hash, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                        (
                            key.scope.value,
                            key.namespace,
                            key.key,
                            data_json,
                            "application/json",
                            content_hash,
                            now,
                            now,
                        ),
                    )

                    item_id = cursor.lastrowid
                    new_version = 1

                    await db.execute(
                        """
                        INSERT INTO storage_metadata
                        (item_id, version, created_by, custom_metadata)
                        VALUES (?, ?, ?, ?)
                    """,
                        (item_id, new_version, agent_id, custom_metadata_json),
                    )

                await db.commit()

                # Return metadata
                return StorageMetadata(
                    version=new_version,
                    created_by=agent_id,
                    updated_by=agent_id,
                    created_at=datetime.fromtimestamp(now),
                    updated_at=datetime.fromtimestamp(now),
                    content_type="application/json",
                    content_hash=content_hash,
                    tags=metadata or {},
                )

        except Exception as e:
            logger.error(f"Failed to store item {key}: {e}")
            raise StorageError(f"Failed to store item: {e}") from e

    async def delete(self, key: StorageKey) -> bool:
        """
        Delete item from storage.

        Args:
            key: Storage key identifying the item

        Returns:
            True if item was deleted, False if it didn't exist
        """
        await self._ensure_db_initialized()

        try:
            async with aiosqlite.connect(str(self.db_path)) as db:
                cursor = await db.execute(
                    """
                    DELETE FROM storage_items
                    WHERE scope = ? AND namespace = ? AND key = ?
                """,
                    (key.scope.value, key.namespace, key.key),
                )

                await db.commit()
                deleted: bool = cursor.rowcount > 0
                return deleted

        except Exception as e:
            logger.error(f"Failed to delete item {key}: {e}")
            raise StorageError(f"Failed to delete item: {e}") from e

    async def exists(self, key: StorageKey) -> bool:
        """
        Check if item exists in storage.

        Args:
            key: Storage key to check

        Returns:
            True if item exists, False otherwise
        """
        await self._ensure_db_initialized()

        try:
            async with aiosqlite.connect(str(self.db_path)) as db:
                cursor = await db.execute(
                    """
                    SELECT 1 FROM storage_items
                    WHERE scope = ? AND namespace = ? AND key = ?
                """,
                    (key.scope.value, key.namespace, key.key),
                )

                row = await cursor.fetchone()
                return row is not None

        except Exception as e:
            logger.error(f"Failed to check existence of {key}: {e}")
            raise StorageError(f"Failed to check existence: {e}") from e

    async def list(
        self, scope: StorageScope, namespace: str, prefix: str | None = None
    ) -> builtins.list[StorageKey]:
        """
        List all keys in a namespace.

        Args:
            scope: Storage scope to search
            namespace: Namespace to list
            prefix: Optional key prefix filter

        Returns:
            List of storage keys matching the criteria
        """
        await self._ensure_db_initialized()

        try:
            async with aiosqlite.connect(str(self.db_path)) as db:
                if prefix:
                    cursor = await db.execute(
                        """
                        SELECT key FROM storage_items
                        WHERE scope = ? AND namespace = ? AND key LIKE ?
                        ORDER BY key
                    """,
                        (scope.value, namespace, f"{prefix}%"),
                    )
                else:
                    cursor = await db.execute(
                        """
                        SELECT key FROM storage_items
                        WHERE scope = ? AND namespace = ?
                        ORDER BY key
                    """,
                        (scope.value, namespace),
                    )

                rows = await cursor.fetchall()
                return [StorageKey(scope, namespace, row[0]) for row in rows]

        except Exception as e:
            logger.error(f"Failed to list keys in {scope.value}/{namespace}: {e}")
            raise StorageError(f"Failed to list keys: {e}") from e

    async def get_metadata(self, key: StorageKey) -> StorageMetadata | None:
        """
        Get metadata for an item without loading the data.

        Args:
            key: Storage key identifying the item

        Returns:
            Storage metadata or None if item doesn't exist
        """
        await self._ensure_db_initialized()

        try:
            async with aiosqlite.connect(str(self.db_path)) as db:
                cursor = await db.execute(
                    """
                    SELECT
                        si.content_type, si.content_hash, si.created_at, si.updated_at,
                        sm.version, sm.created_by, sm.updated_by, sm.custom_metadata
                    FROM storage_items si
                    LEFT JOIN storage_metadata sm ON si.id = sm.item_id
                    WHERE si.scope = ? AND si.namespace = ? AND si.key = ?
                """,
                    (key.scope.value, key.namespace, key.key),
                )

                row = await cursor.fetchone()
                if not row:
                    return None

                (
                    content_type,
                    content_hash,
                    created_at,
                    updated_at,
                    version,
                    created_by,
                    updated_by,
                    custom_metadata_json,
                ) = row

                custom_metadata = (
                    json.loads(custom_metadata_json) if custom_metadata_json else {}
                )

                return StorageMetadata(
                    version=version or 1,
                    created_by=created_by,
                    updated_by=updated_by or created_by,
                    created_at=datetime.fromtimestamp(created_at)
                    if created_at
                    else datetime.utcnow(),
                    updated_at=datetime.fromtimestamp(updated_at)
                    if updated_at
                    else datetime.utcnow(),
                    content_type=content_type,
                    checksum=content_hash,
                    tags=custom_metadata,
                )

        except Exception as e:
            logger.error(f"Failed to get metadata for {key}: {e}")
            raise StorageError(f"Failed to get metadata: {e}") from e

    async def query(
        self,
        scope: StorageScope,
        namespace: str,
        filters: dict[str, Any] | None = None,
        limit: int | None = None,
    ) -> builtins.list[StorageKey]:
        """
        Query items by metadata filters.

        Args:
            scope: Storage scope to search
            namespace: Namespace to query
            filters: Optional metadata filters (basic support)
            limit: Maximum number of results

        Returns:
            List of storage keys matching the filters
        """
        await self._ensure_db_initialized()

        try:
            async with aiosqlite.connect(str(self.db_path)) as db:
                # Basic implementation - can be enhanced for complex filters
                query = """
                    SELECT si.key FROM storage_items si
                    LEFT JOIN storage_metadata sm ON si.id = sm.item_id
                    WHERE si.scope = ? AND si.namespace = ?
                """
                params = [scope.value, namespace]

                # Add simple filters support
                if filters:
                    if "created_by" in filters:
                        query += " AND sm.created_by = ?"
                        params.append(filters["created_by"])

                query += " ORDER BY si.created_at DESC"

                if limit:
                    query += " LIMIT ?"
                    params.append(str(limit))

                cursor = await db.execute(query, params)
                rows = await cursor.fetchall()

                return [StorageKey(scope, namespace, row[0]) for row in rows]

        except Exception as e:
            logger.error(f"Failed to query {scope.value}/{namespace}: {e}")
            raise StorageError(f"Failed to query: {e}") from e

    async def bulk_get(
        self, keys: builtins.list[StorageKey], model: type[T]
    ) -> dict[StorageKey, T | None]:
        """
        Retrieve multiple items at once with optimized SQL.

        Args:
            keys: List of storage keys to retrieve
            model: Pydantic model class for deserialization

        Returns:
            Dictionary mapping keys to values (None if not found)
        """
        await self._ensure_db_initialized()

        try:
            results: dict[StorageKey, T | None] = {}

            if not keys:
                return results

            async with aiosqlite.connect(str(self.db_path)) as db:
                # Group keys by scope/namespace for efficient querying
                key_groups: dict[tuple[str, str], builtins.list[StorageKey]] = {}
                for key in keys:
                    group_key = (key.scope.value, key.namespace)
                    if group_key not in key_groups:
                        key_groups[group_key] = []
                    key_groups[group_key].append(key)

                for (scope, namespace), group_keys in key_groups.items():
                    # Build IN clause for keys in this group
                    key_names = [k.key for k in group_keys]
                    placeholders = ",".join("?" * len(key_names))

                    cursor = await db.execute(
                        f"""
                        SELECT key, data_json FROM storage_items
                        WHERE scope = ? AND namespace = ? AND key IN ({placeholders})
                    """,
                        [scope, namespace] + key_names,
                    )

                    rows = await cursor.fetchall()
                    found_data = {row[0]: row[1] for row in rows}

                    # Process results for this group
                    for key in group_keys:
                        if key.key in found_data:
                            data_json = found_data[key.key]
                            data_dict = json.loads(data_json)
                            results[key] = model.model_validate(data_dict)
                        else:
                            results[key] = None

            return results

        except Exception as e:
            logger.error(f"Failed to bulk get items: {e}")
            raise StorageError(f"Failed to bulk get: {e}") from e
