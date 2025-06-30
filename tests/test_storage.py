"""Tests for storage implementations."""

import shutil
import tempfile
from datetime import datetime
from pathlib import Path

import pytest
from pydantic import BaseModel
from mind_swarm.storage import EnhancedJSONStorage, StorageKey, StorageScope


class TestTask(BaseModel):
    """Test task model for storage tests."""

    id: str
    project_id: str
    name: str
    description: str
    created_by: str = ""
    status: str = "pending"
    metadata: dict[str, str] = {}


class TestEnhancedJSONStorage:
    """Test the Enhanced JSON storage implementation."""

    @pytest.fixture
    def temp_dir(self):
        """Create a temporary directory for testing."""
        temp_dir = tempfile.mkdtemp()
        yield Path(temp_dir)
        shutil.rmtree(temp_dir)

    @pytest.fixture
    def storage(self, temp_dir):
        """Create a test storage instance."""
        return EnhancedJSONStorage(temp_dir)

    @pytest.fixture
    def sample_task(self):
        """Create a sample task."""
        return TestTask(
            id="task123",
            project_id="project123",
            name="Test Task",
            description="A test task",
            created_by="user123",
            metadata={"priority": "high"},
        )

    @pytest.fixture
    def storage_key(self):
        """Create a test storage key."""
        return StorageKey(StorageScope.PROJECT, "project123", "task123")

    @pytest.mark.asyncio
    async def test_put_and_get(self, storage, sample_task, storage_key):
        """Test storing and retrieving an item."""
        # Store
        metadata = await storage.put(storage_key, sample_task, "test_agent")
        assert metadata is not None
        assert metadata.created_by == "test_agent"
        assert metadata.updated_by == "test_agent"

        # Verify exists
        assert await storage.exists(storage_key)

        # Retrieve
        loaded = await storage.get(storage_key, TestTask)
        assert loaded is not None
        assert loaded.id == sample_task.id
        assert loaded.name == sample_task.name
        assert loaded.metadata == sample_task.metadata

    @pytest.mark.asyncio
    async def test_get_nonexistent(self, storage):
        """Test retrieving a non-existent item."""
        key = StorageKey(StorageScope.PROJECT, "nonexistent", "item")
        loaded = await storage.get(key, TestTask)
        assert loaded is None

    @pytest.mark.asyncio
    async def test_delete(self, storage, sample_task, storage_key):
        """Test deleting an item."""
        # Store first
        await storage.put(storage_key, sample_task, "test_agent")
        assert await storage.exists(storage_key)

        # Delete
        deleted = await storage.delete(storage_key)
        assert deleted
        assert not await storage.exists(storage_key)

        # Delete non-existent
        deleted = await storage.delete(storage_key)
        assert not deleted

    @pytest.mark.asyncio
    async def test_list_keys(self, storage):
        """Test listing storage keys."""
        # Empty initially
        keys = await storage.list(StorageScope.PROJECT, "test_project")
        assert keys == []

        # Add some tasks
        task1 = TestTask(
            id="task1", project_id="test_project", name="Task 1", description="Desc 1"
        )
        task2 = TestTask(
            id="task2", project_id="test_project", name="Task 2", description="Desc 2"
        )
        task3 = TestTask(
            id="task3", project_id="test_project", name="Task 3", description="Desc 3"
        )

        key1 = StorageKey(StorageScope.PROJECT, "test_project", "task1")
        key2 = StorageKey(StorageScope.PROJECT, "test_project", "task2")
        key3 = StorageKey(StorageScope.PROJECT, "test_project", "task3")

        await storage.put(key1, task1, "test_agent")
        await storage.put(key2, task2, "test_agent")
        await storage.put(key3, task3, "test_agent")

        # List
        keys = await storage.list(StorageScope.PROJECT, "test_project")
        key_names = sorted([key.key for key in keys])
        assert key_names == ["task1", "task2", "task3"]

    @pytest.mark.asyncio
    async def test_get_metadata(self, storage, sample_task, storage_key):
        """Test getting metadata without loading data."""
        # Store item
        stored_metadata = await storage.put(storage_key, sample_task, "test_agent")

        # Get metadata
        metadata = await storage.get_metadata(storage_key)
        assert metadata is not None
        assert metadata.created_by == "test_agent"
        assert metadata.updated_by == "test_agent"
        assert metadata.created_at == stored_metadata.created_at
        assert metadata.updated_at == stored_metadata.updated_at

    @pytest.mark.asyncio
    async def test_update_existing(self, storage, sample_task, storage_key):
        """Test updating an existing item."""
        # Store original
        await storage.put(storage_key, sample_task, "test_agent")

        # Load and modify
        loaded = await storage.get(storage_key, TestTask)
        assert loaded is not None
        loaded.status = "completed"
        loaded.metadata["priority"] = "low"

        # Save updated
        await storage.put(storage_key, loaded, "test_agent")

        # Load again
        updated = await storage.get(storage_key, TestTask)
        assert updated is not None
        assert updated.status == "completed"
        assert updated.metadata["priority"] == "low"

    @pytest.mark.asyncio
    async def test_bulk_operations(self, storage):
        """Test bulk get and put operations."""
        # Create test data
        tasks = {}
        keys = []
        for i in range(3):
            task = TestTask(
                id=f"task{i}",
                project_id="bulk_test",
                name=f"Task {i}",
                description=f"Description {i}",
            )
            key = StorageKey(StorageScope.PROJECT, "bulk_test", f"task{i}")
            tasks[key] = task
            keys.append(key)

        # Bulk put
        metadata_results = await storage.bulk_put(tasks, "test_agent")
        assert len(metadata_results) == 3

        # Bulk get
        loaded_tasks = await storage.bulk_get(keys, TestTask)
        assert len(loaded_tasks) == 3

        for key in keys:
            assert loaded_tasks[key] is not None
            assert loaded_tasks[key].name == tasks[key].name
