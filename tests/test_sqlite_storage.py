"""
Tests for SQLite storage backend.
"""

import tempfile
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import BaseModel

from mindswarm.storage import SQLiteStorage, StorageKey, StorageScope


class SQLiteSQLiteTestData(BaseModel):
    """Test data model."""

    name: str
    value: int
    timestamp: datetime


class SQLiteSQLiteTestConfig(BaseModel):
    """Test configuration model."""

    enabled: bool
    threshold: float
    features: list[str]


@pytest.fixture
async def sqlite_storage():
    """Create temporary SQLite storage for tests."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        storage = SQLiteStorage(db_path)
        yield storage


class TestSQLiteStorage:
    """Test SQLite storage functionality."""

    @pytest.mark.asyncio
    async def test_put_and_get(self, sqlite_storage):
        """Test basic put and get operations."""
        test_data = SQLiteTestData(
            name="test_item", value=42, timestamp=datetime.utcnow()
        )
        key = StorageKey(StorageScope.PROJECT, "test_project", "test_key")

        # Store data
        metadata = await sqlite_storage.put(key, test_data, "test-agent")
        assert metadata.version == 1
        assert metadata.created_by == "test-agent"
        assert metadata.content_type == "application/json"

        # Retrieve data
        retrieved = await sqlite_storage.get(key, SQLiteTestData)
        assert retrieved is not None
        assert retrieved.name == test_data.name
        assert retrieved.value == test_data.value

    @pytest.mark.asyncio
    async def test_update_versioning(self, sqlite_storage):
        """Test that updates increment version."""
        test_data = SQLiteTestData(name="test", value=1, timestamp=datetime.utcnow())
        key = StorageKey(StorageScope.USER, "user_123", "config")

        # Store initial data
        metadata1 = await sqlite_storage.put(key, test_data, "agent1")
        assert metadata1.version == 1

        # Update data
        test_data.value = 2
        metadata2 = await sqlite_storage.put(key, test_data, "agent2")
        assert metadata2.version == 2
        assert metadata2.updated_by == "agent2"

    @pytest.mark.asyncio
    async def test_delete(self, sqlite_storage):
        """Test delete operation."""
        test_data = SQLiteTestData(name="temp", value=99, timestamp=datetime.utcnow())
        key = StorageKey(StorageScope.SYSTEM, "global", "temp_item")

        # Store data
        await sqlite_storage.put(key, test_data, "test-agent")

        # Verify exists
        assert await sqlite_storage.exists(key)

        # Delete
        deleted = await sqlite_storage.delete(key)
        assert deleted is True

        # Verify gone
        assert not await sqlite_storage.exists(key)

        # Delete non-existent
        deleted_again = await sqlite_storage.delete(key)
        assert deleted_again is False

    @pytest.mark.asyncio
    async def test_list_keys(self, sqlite_storage):
        """Test listing keys in namespace."""
        namespace = "test_list"

        # Store multiple items
        for i in range(3):
            test_data = SQLiteTestData(
                name=f"item_{i}", value=i, timestamp=datetime.utcnow()
            )
            key = StorageKey(StorageScope.PROJECT, namespace, f"item_{i}")
            await sqlite_storage.put(key, test_data, "test-agent")

        # List items
        keys = await sqlite_storage.list(StorageScope.PROJECT, namespace)
        assert len(keys) == 3
        key_names = [k.key for k in keys]
        assert "item_0" in key_names
        assert "item_1" in key_names
        assert "item_2" in key_names

    @pytest.mark.asyncio
    async def test_list_with_prefix(self, sqlite_storage):
        """Test listing keys with prefix filter."""
        namespace = "prefix_test"

        # Store items with different prefixes
        items = [
            ("user_config", 1),
            ("user_settings", 2),
            ("admin_config", 3),
            ("system_log", 4),
        ]

        for name, value in items:
            test_data = SQLiteTestData(
                name=name, value=value, timestamp=datetime.utcnow()
            )
            key = StorageKey(StorageScope.PROJECT, namespace, name)
            await sqlite_storage.put(key, test_data, "test-agent")

        # List with prefix
        user_keys = await sqlite_storage.list(StorageScope.PROJECT, namespace, "user_")
        assert len(user_keys) == 2
        user_names = [k.key for k in user_keys]
        assert "user_config" in user_names
        assert "user_settings" in user_names

    @pytest.mark.asyncio
    async def test_get_metadata(self, sqlite_storage):
        """Test getting metadata without loading data."""
        test_data = SQLiteTestData(
            name="meta_test", value=42, timestamp=datetime.utcnow()
        )
        key = StorageKey(StorageScope.PROJECT, "metadata_test", "item")
        custom_meta = {"category": "test", "priority": "high"}

        # Store with custom metadata
        await sqlite_storage.put(key, test_data, "test-agent", custom_meta)

        # Get metadata
        metadata = await sqlite_storage.get_metadata(key)
        assert metadata is not None
        assert metadata.version == 1
        assert metadata.created_by == "test-agent"
        assert metadata.content_type == "application/json"
        assert metadata.tags == custom_meta

    @pytest.mark.asyncio
    async def test_nonexistent_operations(self, sqlite_storage):
        """Test operations on non-existent items."""
        key = StorageKey(StorageScope.PROJECT, "nonexistent", "missing")

        # Get non-existent
        data = await sqlite_storage.get(key, SQLiteTestData)
        assert data is None

        # Get metadata for non-existent
        metadata = await sqlite_storage.get_metadata(key)
        assert metadata is None

        # Check existence
        assert not await sqlite_storage.exists(key)

    @pytest.mark.asyncio
    async def test_different_scopes(self, sqlite_storage):
        """Test that different scopes are isolated."""
        test_data = SQLiteTestData(
            name="scope_test", value=42, timestamp=datetime.utcnow()
        )

        # Store same key in different scopes
        project_key = StorageKey(StorageScope.PROJECT, "test", "item")
        user_key = StorageKey(StorageScope.USER, "test", "item")
        system_key = StorageKey(StorageScope.SYSTEM, "test", "item")

        await sqlite_storage.put(project_key, test_data, "agent1")
        test_data.value = 100
        await sqlite_storage.put(user_key, test_data, "agent2")
        test_data.value = 200
        await sqlite_storage.put(system_key, test_data, "agent3")

        # Verify isolation
        project_data = await sqlite_storage.get(project_key, SQLiteTestData)
        user_data = await sqlite_storage.get(user_key, SQLiteTestData)
        system_data = await sqlite_storage.get(system_key, SQLiteTestData)

        assert project_data.value == 42
        assert user_data.value == 100
        assert system_data.value == 200

    @pytest.mark.asyncio
    async def test_bulk_get(self, sqlite_storage):
        """Test bulk get operation."""
        # Store multiple items
        items = []
        for i in range(5):
            test_data = SQLiteTestData(
                name=f"bulk_{i}", value=i * 10, timestamp=datetime.utcnow()
            )
            key = StorageKey(StorageScope.PROJECT, "bulk_test", f"item_{i}")
            await sqlite_storage.put(key, test_data, "test-agent")
            items.append((key, test_data))

        # Bulk get
        keys = [item[0] for item in items]
        results = await sqlite_storage.bulk_get(keys, SQLiteTestData)

        assert len(results) == 5
        for key, expected_data in items:
            retrieved = results[key]
            assert retrieved is not None
            assert retrieved.name == expected_data.name
            assert retrieved.value == expected_data.value

    @pytest.mark.asyncio
    async def test_bulk_get_with_missing(self, sqlite_storage):
        """Test bulk get with some missing items."""
        # Store only some items
        existing_keys = []
        for i in range(3):
            test_data = SQLiteTestData(
                name=f"existing_{i}", value=i, timestamp=datetime.utcnow()
            )
            key = StorageKey(StorageScope.PROJECT, "bulk_missing", f"item_{i}")
            await sqlite_storage.put(key, test_data, "test-agent")
            existing_keys.append(key)

        # Add non-existent keys
        missing_keys = [
            StorageKey(StorageScope.PROJECT, "bulk_missing", "missing_1"),
            StorageKey(StorageScope.PROJECT, "bulk_missing", "missing_2"),
        ]

        all_keys = existing_keys + missing_keys
        results = await sqlite_storage.bulk_get(all_keys, SQLiteTestData)

        assert len(results) == 5

        # Check existing items
        for key in existing_keys:
            assert results[key] is not None

        # Check missing items
        for key in missing_keys:
            assert results[key] is None

    @pytest.mark.asyncio
    async def test_query_basic(self, sqlite_storage):
        """Test basic query functionality."""
        namespace = "query_test"

        # Store items by different agents
        items = [
            ("item1", "agent1"),
            ("item2", "agent1"),
            ("item3", "agent2"),
        ]

        for name, agent in items:
            test_data = SQLiteTestData(name=name, value=1, timestamp=datetime.utcnow())
            key = StorageKey(StorageScope.PROJECT, namespace, name)
            await sqlite_storage.put(key, test_data, agent)

        # Query by created_by filter
        agent1_keys = await sqlite_storage.query(
            StorageScope.PROJECT, namespace, filters={"created_by": "agent1"}
        )

        assert len(agent1_keys) == 2
        agent1_names = [k.key for k in agent1_keys]
        assert "item1" in agent1_names
        assert "item2" in agent1_names

    @pytest.mark.asyncio
    async def test_query_with_limit(self, sqlite_storage):
        """Test query with limit."""
        namespace = "limit_test"

        # Store multiple items
        for i in range(10):
            test_data = SQLiteTestData(
                name=f"item_{i}", value=i, timestamp=datetime.utcnow()
            )
            key = StorageKey(
                StorageScope.PROJECT, namespace, f"item_{i:02d}"
            )  # Zero-pad for ordering
            await sqlite_storage.put(key, test_data, "test-agent")

        # Query with limit
        limited_keys = await sqlite_storage.query(
            StorageScope.PROJECT, namespace, limit=3
        )

        assert len(limited_keys) == 3
