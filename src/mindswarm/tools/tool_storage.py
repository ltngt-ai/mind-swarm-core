"""
Tool storage API for simplified storage access.

This module provides a simplified storage interface for tools, abstracting
away the complexity of storage scopes, permissions, and backend details.
"""

from typing import TypeVar

from pydantic import BaseModel

from ..core.logging import get_logger
from ..storage.core import StorageKey, StorageMetadata, StorageScope
from ..storage.service import StorageService

T = TypeVar("T", bound=BaseModel)
logger = get_logger(__name__)


class ToolStorage:
    """
    Simplified storage API for tools.

    This class provides convenient methods for tools to access storage
    without needing to understand storage scopes, keys, or permissions.
    """

    def __init__(
        self,
        agent_id: str,
        project_id: str | None,
        user_id: str | None,
        storage_service: StorageService,
    ):
        """
        Initialize tool storage.

        Args:
            agent_id: ID of the agent using the storage
            project_id: ID of the current project (if any)
            user_id: ID of the current user (if any)
            storage_service: Storage service instance
        """
        self.agent_id = agent_id
        self.project_id = project_id
        self.user_id = user_id
        self._storage = storage_service

    # Project storage methods
    async def get_project_data(
        self, namespace: str, key: str, model: type[T]
    ) -> T | None:
        """
        Get data from project storage.

        Args:
            namespace: Namespace within the project
            key: Item key
            model: Pydantic model for deserialization

        Returns:
            Deserialized item or None if not found

        Raises:
            ValueError: If no project context is available
        """
        if not self.project_id:
            raise ValueError("No project context available")

        storage_key = StorageKey(
            StorageScope.PROJECT, f"{self.project_id}/{namespace}", key
        )

        return await self._storage.get(storage_key, model, self.agent_id)

    async def put_project_data(
        self, namespace: str, key: str, data: BaseModel
    ) -> StorageMetadata:
        """
        Store data in project storage.

        Args:
            namespace: Namespace within the project
            key: Item key
            data: Data to store

        Returns:
            Storage metadata

        Raises:
            ValueError: If no project context is available
        """
        if not self.project_id:
            raise ValueError("No project context available")

        storage_key = StorageKey(
            StorageScope.PROJECT, f"{self.project_id}/{namespace}", key
        )

        return await self._storage.put(storage_key, data, self.agent_id)

    async def delete_project_data(self, namespace: str, key: str) -> bool:
        """
        Delete data from project storage.

        Args:
            namespace: Namespace within the project
            key: Item key

        Returns:
            True if item was deleted, False if it didn't exist
        """
        if not self.project_id:
            raise ValueError("No project context available")

        storage_key = StorageKey(
            StorageScope.PROJECT, f"{self.project_id}/{namespace}", key
        )

        return await self._storage.delete(storage_key, self.agent_id)

    async def list_project_data(
        self, namespace: str, prefix: str | None = None
    ) -> list[str]:
        """
        List keys in project namespace.

        Args:
            namespace: Namespace within the project
            prefix: Optional key prefix filter

        Returns:
            List of item keys
        """
        if not self.project_id:
            raise ValueError("No project context available")

        keys = await self._storage.list(
            StorageScope.PROJECT,
            f"{self.project_id}/{namespace}",
            self.agent_id,
            prefix,
        )

        return [k.key for k in keys]

    # User storage methods
    async def get_user_data(self, namespace: str, key: str, model: type[T]) -> T | None:
        """
        Get data from user storage.

        Args:
            namespace: Namespace within the user scope
            key: Item key
            model: Pydantic model for deserialization

        Returns:
            Deserialized item or None if not found
        """
        if not self.user_id:
            raise ValueError("No user context available")

        storage_key = StorageKey(StorageScope.USER, f"{self.user_id}/{namespace}", key)

        return await self._storage.get(storage_key, model, self.agent_id)

    async def put_user_data(
        self, namespace: str, key: str, data: BaseModel
    ) -> StorageMetadata:
        """
        Store data in user storage.

        Args:
            namespace: Namespace within the user scope
            key: Item key
            data: Data to store

        Returns:
            Storage metadata
        """
        if not self.user_id:
            raise ValueError("No user context available")

        storage_key = StorageKey(StorageScope.USER, f"{self.user_id}/{namespace}", key)

        return await self._storage.put(storage_key, data, self.agent_id)

    async def delete_user_data(self, namespace: str, key: str) -> bool:
        """
        Delete data from user storage.

        Args:
            namespace: Namespace within the user scope
            key: Item key

        Returns:
            True if item was deleted, False if it didn't exist
        """
        if not self.user_id:
            raise ValueError("No user context available")

        storage_key = StorageKey(StorageScope.USER, f"{self.user_id}/{namespace}", key)

        return await self._storage.delete(storage_key, self.agent_id)

    async def list_user_data(
        self, namespace: str, prefix: str | None = None
    ) -> list[str]:
        """
        List keys in user namespace.

        Args:
            namespace: Namespace within the user scope
            prefix: Optional key prefix filter

        Returns:
            List of item keys
        """
        if not self.user_id:
            raise ValueError("No user context available")

        keys = await self._storage.list(
            StorageScope.USER,
            f"{self.user_id}/{namespace}",
            self.agent_id,
            prefix,
        )

        return [k.key for k in keys]

    # Agent state methods
    async def get_state(self, key: str, model: type[T]) -> T | None:
        """
        Get agent-specific state.

        Args:
            key: State key
            model: Pydantic model for deserialization

        Returns:
            Deserialized state or None if not found
        """
        if not self.project_id:
            raise ValueError("No project context available")

        storage_key = StorageKey(
            StorageScope.PROJECT,
            f"{self.project_id}/agents/{self.agent_id}/state",
            key,
        )

        return await self._storage.get(storage_key, model, self.agent_id)

    async def put_state(self, key: str, data: BaseModel) -> StorageMetadata:
        """
        Store agent-specific state.

        Args:
            key: State key
            data: State data to store

        Returns:
            Storage metadata
        """
        if not self.project_id:
            raise ValueError("No project context available")

        storage_key = StorageKey(
            StorageScope.PROJECT,
            f"{self.project_id}/agents/{self.agent_id}/state",
            key,
        )

        return await self._storage.put(storage_key, data, self.agent_id)

    # Convenience methods for common patterns
    async def get_task_data(self, task_id: str, model: type[T]) -> T | None:
        """
        Get task data.

        Args:
            task_id: Task identifier
            model: Pydantic model for deserialization

        Returns:
            Task data or None if not found
        """
        return await self.get_project_data("tasks", task_id, model)

    async def put_task_data(self, task_id: str, data: BaseModel) -> StorageMetadata:
        """
        Store task data.

        Args:
            task_id: Task identifier
            data: Task data to store

        Returns:
            Storage metadata
        """
        return await self.put_project_data("tasks", task_id, data)

    async def get_config(self, key: str, model: type[T]) -> T | None:
        """
        Get configuration data.

        Args:
            key: Configuration key
            model: Pydantic model for deserialization

        Returns:
            Configuration data or None if not found
        """
        return await self.get_state(f"config_{key}", model)

    async def put_config(self, key: str, data: BaseModel) -> StorageMetadata:
        """
        Store configuration data.

        Args:
            key: Configuration key
            data: Configuration data to store

        Returns:
            Storage metadata
        """
        return await self.put_state(f"config_{key}", data)

    # Secret management (encrypted storage)
    async def get_secret(self, key: str) -> str | None:
        """
        Get encrypted secret from user storage.

        Args:
            key: Secret key

        Returns:
            Decrypted secret value or None if not found
        """
        from ..storage.encryption import EncryptedData, decrypt_secret

        encrypted_data = await self.get_user_data("secrets", key, EncryptedData)
        if not encrypted_data:
            return None
        
        try:
            return decrypt_secret(encrypted_data)
        except Exception as e:
            logger.error(f"Failed to decrypt secret '{key}': {e}")
            return None

    async def put_secret(self, key: str, value: str) -> StorageMetadata:
        """
        Store encrypted secret in user storage.

        Args:
            key: Secret key
            value: Secret value to encrypt and store

        Returns:
            Storage metadata
        """
        from ..storage.encryption import encrypt_secret

        try:
            encrypted_data = encrypt_secret(value)
            return await self.put_user_data("secrets", key, encrypted_data)
        except Exception as e:
            logger.error(f"Failed to encrypt secret '{key}': {e}")
            raise

    # Metadata and utility methods
    async def get_metadata(self, namespace: str, key: str) -> StorageMetadata | None:
        """
        Get metadata for an item.

        Args:
            namespace: Item namespace
            key: Item key

        Returns:
            Storage metadata or None if not found
        """
        if not self.project_id:
            raise ValueError("No project context available")

        storage_key = StorageKey(
            StorageScope.PROJECT, f"{self.project_id}/{namespace}", key
        )

        return await self._storage.get_metadata(storage_key, self.agent_id)

    async def exists(self, namespace: str, key: str) -> bool:
        """
        Check if an item exists.

        Args:
            namespace: Item namespace
            key: Item key

        Returns:
            True if item exists and is accessible
        """
        if not self.project_id:
            return False

        storage_key = StorageKey(
            StorageScope.PROJECT, f"{self.project_id}/{namespace}", key
        )

        return await self._storage.exists(storage_key, self.agent_id)
