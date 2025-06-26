"""Tests for storage implementations."""

import pytest
import asyncio
from pathlib import Path
import tempfile
import shutil

from mindswarm.storage import JSONStorage, StorageError
from mindswarm.schemas import Task


class TestJSONStorage:
    """Test the JSON storage implementation."""
    
    @pytest.fixture
    def temp_dir(self):
        """Create a temporary directory for testing."""
        temp_dir = tempfile.mkdtemp()
        yield Path(temp_dir)
        shutil.rmtree(temp_dir)
    
    @pytest.fixture
    def storage(self, temp_dir):
        """Create a test storage instance."""
        return JSONStorage(temp_dir)
    
    @pytest.fixture
    def sample_task(self):
        """Create a sample task."""
        return Task(
            id="task123",
            project_id="project123",
            name="Test Task",
            description="A test task",
            created_by="user123",
            metadata={"priority": "high"}
        )
    
    @pytest.mark.asyncio
    async def test_save_and_load(self, storage, sample_task):
        """Test saving and loading an item."""
        # Save
        await storage.save("task123", sample_task)
        
        # Verify file exists
        assert await storage.exists("task123")
        
        # Load
        loaded = await storage.load("task123", Task)
        assert loaded is not None
        assert loaded.id == sample_task.id
        assert loaded.name == sample_task.name
        assert loaded.metadata == sample_task.metadata
    
    @pytest.mark.asyncio
    async def test_load_nonexistent(self, storage):
        """Test loading a non-existent item."""
        loaded = await storage.load("nonexistent", Task)
        assert loaded is None
    
    @pytest.mark.asyncio
    async def test_delete(self, storage, sample_task):
        """Test deleting an item."""
        # Save first
        await storage.save("task123", sample_task)
        assert await storage.exists("task123")
        
        # Delete
        deleted = await storage.delete("task123")
        assert deleted
        assert not await storage.exists("task123")
        
        # Delete non-existent
        deleted = await storage.delete("nonexistent")
        assert not deleted
    
    @pytest.mark.asyncio
    async def test_list_ids(self, storage):
        """Test listing item IDs."""
        # Empty initially
        ids = await storage.list_ids()
        assert ids == []
        
        # Add some tasks
        task1 = Task(id="task1", project_id="proj1", name="Task 1", description="Desc 1")
        task2 = Task(id="task2", project_id="proj1", name="Task 2", description="Desc 2")
        task3 = Task(id="task3", project_id="proj1", name="Task 3", description="Desc 3")
        
        await storage.save("task1", task1)
        await storage.save("task2", task2)
        await storage.save("task3", task3)
        
        # List
        ids = await storage.list_ids()
        assert sorted(ids) == ["task1", "task2", "task3"]
    
    @pytest.mark.asyncio
    async def test_clear(self, storage):
        """Test clearing storage."""
        # Add some tasks
        task1 = Task(id="task1", project_id="proj1", name="Task 1", description="Desc 1")
        task2 = Task(id="task2", project_id="proj1", name="Task 2", description="Desc 2")
        
        await storage.save("task1", task1)
        await storage.save("task2", task2)
        
        assert len(await storage.list_ids()) == 2
        
        # Clear
        await storage.clear()
        assert len(await storage.list_ids()) == 0
    
    @pytest.mark.asyncio
    async def test_load_all(self, storage):
        """Test loading all items."""
        # Add some tasks
        task1 = Task(id="task1", project_id="proj1", name="Task 1", description="Desc 1")
        task2 = Task(id="task2", project_id="proj1", name="Task 2", description="Desc 2")
        
        await storage.save("task1", task1)
        await storage.save("task2", task2)
        
        # Load all
        all_tasks = await storage.load_all(Task)
        assert len(all_tasks) == 2
        assert "task1" in all_tasks
        assert "task2" in all_tasks
        assert all_tasks["task1"].name == "Task 1"
        assert all_tasks["task2"].name == "Task 2"
    
    @pytest.mark.asyncio
    async def test_sanitize_id(self, storage):
        """Test ID sanitization."""
        # Valid IDs
        assert storage.sanitize_id("task123") == "task123"
        assert storage.sanitize_id("task-123") == "task-123"
        assert storage.sanitize_id("task_123") == "task_123"
        assert storage.sanitize_id("task.123") == "task.123"
        
        # Invalid characters removed
        assert storage.sanitize_id("task/123") == "task_123"
        assert storage.sanitize_id("task\\123") == "task_123"
        assert storage.sanitize_id("../task123") == "__task123"  # .. becomes __
        assert storage.sanitize_id("task@123!") == "task123"
        
        # Empty ID
        with pytest.raises(ValueError):
            storage.sanitize_id("")
        
        # All invalid characters
        with pytest.raises(ValueError):
            storage.sanitize_id("@#$%")
    
    @pytest.mark.asyncio
    async def test_concurrent_operations(self, storage):
        """Test concurrent save/load operations."""
        tasks = []
        
        # Create multiple tasks
        for i in range(10):
            task = Task(
                id=f"task{i}",
                project_id="proj1",
                name=f"Task {i}",
                description=f"Description {i}"
            )
            tasks.append(task)
        
        # Save concurrently
        await asyncio.gather(*[
            storage.save(f"task{i}", task) 
            for i, task in enumerate(tasks)
        ])
        
        # Load concurrently
        loaded_tasks = await asyncio.gather(*[
            storage.load(f"task{i}", Task)
            for i in range(10)
        ])
        
        # Verify all loaded correctly
        for i, loaded in enumerate(loaded_tasks):
            assert loaded is not None
            assert loaded.id == f"task{i}"
            assert loaded.name == f"Task {i}"
    
    @pytest.mark.asyncio
    async def test_update_existing(self, storage, sample_task):
        """Test updating an existing item."""
        # Save original
        await storage.save("task123", sample_task)
        
        # Load and modify
        loaded = await storage.load("task123", Task)
        loaded.update_status("completed")
        loaded.metadata["priority"] = "low"
        
        # Save updated
        await storage.save("task123", loaded)
        
        # Load again
        updated = await storage.load("task123", Task)
        assert updated.status == "completed"
        assert updated.metadata["priority"] == "low"
        assert updated.completed_at is not None