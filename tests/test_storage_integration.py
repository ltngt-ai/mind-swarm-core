"""
Integration tests for the storage system.

These tests verify that the storage system works end-to-end with real
backends and tool contexts.
"""

import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, Any

import pytest
from pydantic import BaseModel

from mindswarm.storage import (
    EnhancedJSONStorage,
    StorageKey,
    StorageScope,
    StorageService,
)
from mindswarm.tools.tool_context import ToolContext
from mindswarm.tools.tool_storage import ToolStorage


class IntegrationIntegrationTestData(BaseModel):
    """Test data model."""

    name: str
    value: int
    timestamp: datetime


class IntegrationIntegrationTestConfig(BaseModel):
    """Test configuration model."""

    enabled: bool
    threshold: float
    features: list[str]


@pytest.fixture
def temp_storage():
    """Create temporary storage for tests."""
    with tempfile.TemporaryDirectory() as tmpdir:
        backend = EnhancedJSONStorage(Path(tmpdir))
        service = StorageService(backend, enable_cache=True)
        yield service


@pytest.fixture
def tool_context():
    """Create test tool context."""
    return ToolContext(
        agent_id="test-agent-123",
        project_id="test-project-456",
        user_id="test-user-789",
    )


@pytest.fixture
def tool_storage(temp_storage, tool_context):
    """Create tool storage instance."""
    return ToolStorage(
        agent_id=tool_context.agent_id,
        project_id=tool_context.project_id,
        user_id=tool_context.user_id,
        storage_service=temp_storage,
    )


class TestStorageBasics:
    """Test basic storage operations."""

    @pytest.mark.asyncio
    async def test_store_and_retrieve_data(self, tool_storage):
        """Test storing and retrieving project data."""
        # Create test data
        test_data = IntegrationTestData(
            name="test_item", value=42, timestamp=datetime.utcnow()
        )

        # Store data
        metadata = await tool_storage.put_project_data(
            namespace="test_namespace", key="test_key", data=test_data
        )

        assert metadata.version == 1
        assert metadata.created_by == "test-agent-123"

        # Retrieve data
        retrieved = await tool_storage.get_project_data(
            namespace="test_namespace", key="test_key", model=IntegrationTestData
        )

        assert retrieved is not None
        assert retrieved.name == "test_item"
        assert retrieved.value == 42

    @pytest.mark.asyncio
    async def test_data_versioning(self, tool_storage):
        """Test that data versioning works correctly."""
        # Store initial data
        test_data = IntegrationTestData(
            name="test", value=1, timestamp=datetime.utcnow()
        )
        metadata1 = await tool_storage.put_project_data("test", "item", test_data)
        assert metadata1.version == 1

        # Update data
        test_data.value = 2
        metadata2 = await tool_storage.put_project_data("test", "item", test_data)
        assert metadata2.version == 2
        assert metadata2.updated_by == "test-agent-123"

    @pytest.mark.asyncio
    async def test_list_data(self, tool_storage):
        """Test listing data in a namespace."""
        # Store multiple items
        for i in range(3):
            test_data = IntegrationTestData(
                name=f"item_{i}", value=i, timestamp=datetime.utcnow()
            )
            await tool_storage.put_project_data("test_list", f"item_{i}", test_data)

        # List items
        keys = await tool_storage.list_project_data("test_list")
        assert len(keys) == 3
        assert "item_0" in keys
        assert "item_1" in keys
        assert "item_2" in keys

    @pytest.mark.asyncio
    async def test_delete_data(self, tool_storage):
        """Test deleting data."""
        # Store data
        test_data = IntegrationTestData(
            name="temp", value=99, timestamp=datetime.utcnow()
        )
        await tool_storage.put_project_data("test_delete", "temp_item", test_data)

        # Verify it exists
        assert await tool_storage.exists("test_delete", "temp_item")

        # Delete it
        deleted = await tool_storage.delete_project_data("test_delete", "temp_item")
        assert deleted is True

        # Verify it's gone
        assert not await tool_storage.exists("test_delete", "temp_item")


class TestAgentState:
    """Test agent state management."""

    @pytest.mark.asyncio
    async def test_agent_state_storage(self, tool_storage):
        """Test storing and retrieving agent state."""
        config = IntegrationTestConfig(
            enabled=True, threshold=0.85, features=["auto_save", "notifications"]
        )

        # Store state
        metadata = await tool_storage.put_state("config", config)
        assert metadata.created_by == "test-agent-123"

        # Retrieve state
        retrieved = await tool_storage.get_state("config", IntegrationTestConfig)
        assert retrieved is not None
        assert retrieved.enabled is True
        assert retrieved.threshold == 0.85
        assert "auto_save" in retrieved.features

    @pytest.mark.asyncio
    async def test_convenience_methods(self, tool_storage):
        """Test convenience methods for common patterns."""
        config = IntegrationTestConfig(enabled=False, threshold=0.5, features=["basic"])

        # Test config convenience methods
        await tool_storage.put_config("agent_settings", config)
        retrieved = await tool_storage.get_config(
            "agent_settings", IntegrationTestConfig
        )

        assert retrieved is not None
        assert retrieved.enabled is False
        assert retrieved.threshold == 0.5


class TestTaskData:
    """Test task data management."""

    @pytest.mark.asyncio
    async def test_task_data_storage(self, tool_storage):
        """Test storing and retrieving task data."""
        task_data = IntegrationTestData(
            name="important_task", value=100, timestamp=datetime.utcnow()
        )

        # Store task data
        metadata = await tool_storage.put_task_data("task_123", task_data)
        assert metadata.version == 1

        # Retrieve task data
        retrieved = await tool_storage.get_task_data("task_123", IntegrationTestData)
        assert retrieved is not None
        assert retrieved.name == "important_task"
        assert retrieved.value == 100


class TestSecrets:
    """Test secret management."""

    @pytest.mark.asyncio
    async def test_secret_storage(self, tool_storage):
        """Test storing and retrieving secrets."""
        secret_value = "super_secret_api_key_12345"

        # Store secret
        metadata = await tool_storage.put_secret("api_key", secret_value)
        assert metadata.created_by == "test-agent-123"

        # Retrieve secret
        retrieved = await tool_storage.get_secret("api_key")
        assert retrieved == secret_value

    @pytest.mark.asyncio
    async def test_nonexistent_secret(self, tool_storage):
        """Test retrieving a nonexistent secret."""
        retrieved = await tool_storage.get_secret("nonexistent_key")
        assert retrieved is None


class TestErrorHandling:
    """Test error handling and edge cases."""

    @pytest.mark.asyncio
    async def test_no_project_context(self):
        """Test operations without project context."""
        # Create storage without project context
        tool_storage = ToolStorage(
            agent_id="test-agent",
            project_id=None,  # No project
            user_id="test-user",
            storage_service=None,  # Won't be used
        )

        # Should raise ValueError for project operations
        with pytest.raises(ValueError, match="No project context available"):
            await tool_storage.get_project_data("test", "key", IntegrationTestData)

        with pytest.raises(ValueError, match="No project context available"):
            await tool_storage.put_project_data(
                "test",
                "key",
                IntegrationTestData(name="test", value=1, timestamp=datetime.utcnow()),
            )

    @pytest.mark.asyncio
    async def test_no_user_context(self):
        """Test operations without user context."""
        # Create storage without user context
        tool_storage = ToolStorage(
            agent_id="test-agent",
            project_id="test-project",
            user_id=None,  # No user
            storage_service=None,  # Won't be used
        )

        # Should raise ValueError for user operations
        with pytest.raises(ValueError, match="No user context available"):
            await tool_storage.get_user_data("test", "key", IntegrationTestData)

        with pytest.raises(ValueError, match="No user context available"):
            await tool_storage.put_user_data(
                "test",
                "key",
                IntegrationTestData(name="test", value=1, timestamp=datetime.utcnow()),
            )


class TestMetadata:
    """Test metadata operations."""

    @pytest.mark.asyncio
    async def test_get_metadata(self, tool_storage):
        """Test retrieving metadata."""
        # Store data
        test_data = IntegrationTestData(
            name="meta_test", value=42, timestamp=datetime.utcnow()
        )
        await tool_storage.put_project_data("meta_namespace", "meta_key", test_data)

        # Get metadata
        metadata = await tool_storage.get_metadata("meta_namespace", "meta_key")
        assert metadata is not None
        assert metadata.version == 1
        assert metadata.created_by == "test-agent-123"
        assert metadata.content_type == "application/json"


@pytest.mark.asyncio
async def test_tool_storage_user_methods(temp_storage):
    """Test ToolStorage user data methods."""
    from mindswarm.tools.tool_storage import ToolStorage

    # Create tool storage with user context
    tool_storage = ToolStorage(
        agent_id="test-agent",
        project_id="test-project",
        user_id="test-user",
        storage_service=temp_storage,
    )

    # Test storing user data
    test_data = IntegrationTestData(
        name="user-secret", value=123, timestamp=datetime.utcnow()
    )
    metadata = await tool_storage.put_user_data("secrets", "api-key", test_data)

    assert metadata.created_by == "test-agent"
    assert metadata.version == 1

    # Test retrieving user data
    retrieved = await tool_storage.get_user_data(
        "secrets", "api-key", IntegrationTestData
    )
    assert retrieved is not None
    assert retrieved.name == "user-secret"
    assert retrieved.value == 123

    # Test listing user data
    keys = await tool_storage.list_user_data("secrets")
    assert "api-key" in keys

    # Test deleting user data
    deleted = await tool_storage.delete_user_data("secrets", "api-key")
    assert deleted is True

    # Verify deletion
    retrieved_after_delete = await tool_storage.get_user_data(
        "secrets", "api-key", IntegrationTestData
    )
    assert retrieved_after_delete is None

    # Test deleting non-existent data
    deleted_nonexistent = await tool_storage.delete_user_data("secrets", "nonexistent")
    assert deleted_nonexistent is False


@pytest.mark.asyncio
async def test_encrypted_secret_storage(temp_storage):
    """Test encrypted secret storage functionality."""
    import os
    from mindswarm.tools.tool_storage import ToolStorage

    # Set encryption key for test
    os.environ["MINDSWARM_ENCRYPTION_KEY"] = "test-key-for-secret-storage-testing"

    try:
        # Create tool storage with user context
        tool_storage = ToolStorage(
            agent_id="test-agent",
            project_id="test-project",
            user_id="test-user",
            storage_service=temp_storage,
        )

        # Test storing encrypted secret
        secret_value = "super-secret-api-key-12345"
        metadata = await tool_storage.put_secret("github_token", secret_value)

        assert metadata.created_by == "test-agent"
        assert metadata.version == 1

        # Test retrieving encrypted secret
        retrieved_secret = await tool_storage.get_secret("github_token")
        assert retrieved_secret == secret_value

        # Test retrieving non-existent secret
        missing_secret = await tool_storage.get_secret("nonexistent_key")
        assert missing_secret is None

        # Verify that the stored data is actually encrypted by checking raw storage
        from mindswarm.storage.encryption import EncryptedData
        from mindswarm.storage.core import StorageKey, StorageScope

        storage_key = StorageKey(StorageScope.USER, "test-user/secrets", "github_token")
        raw_encrypted = await temp_storage.get(storage_key, EncryptedData, "test-agent")

        # The raw stored data should be encrypted (not the original secret)
        assert raw_encrypted is not None
        assert raw_encrypted.encrypted_value != secret_value
        assert raw_encrypted.algorithm == "Fernet"
        assert raw_encrypted.salt

    finally:
        # Clean up environment
        if "MINDSWARM_ENCRYPTION_KEY" in os.environ:
            del os.environ["MINDSWARM_ENCRYPTION_KEY"]
