"""
Persistent Mailbox Registry - Stores mailbox registrations in storage system.

This extends the basic MailboxRegistry to persist registrations across
server restarts using the Mind-Swarm storage system.
"""

import asyncio
from typing import Any

from mind_swarm.core.logging import get_logger
from mind_swarm.schemas.mailbox import MailboxInfoModel
from mind_swarm.storage.core import StorageKey, StorageScope

from .mailbox_registry import MailboxInfo, MailboxRegistry

logger = get_logger(__name__)


class PersistentMailboxRegistry(MailboxRegistry):
    """Registry that persists mailbox registrations to storage.

    This registry extends the basic MailboxRegistry by saving all
    registrations to the storage system, allowing them to survive
    server restarts.
    """

    def __init__(self, storage: Any) -> None:
        """Initialize the persistent mailbox registry.

        Args:
            storage: Storage backend for persistence
        """
        super().__init__()
        self.storage = storage
        self._loading = False  # Prevent storage during initial load

    async def load_from_storage(self) -> None:
        """Load all mailbox registrations from storage."""
        logger.info("Loading mailbox registrations from storage...")
        self._loading = True

        try:
            # Get all mailbox keys from storage
            keys = await self.storage.list(StorageScope.SYSTEM, "mailboxes", "system")

            loaded_count = 0
            for key in keys:
                try:
                    info_model = await self.storage.get(key, MailboxInfoModel, "system")
                    if info_model:
                        # Convert Pydantic model back to MailboxInfo
                        info = MailboxInfo(
                            email_address=info_model.email_address,
                            agent_id=info_model.agent_id,
                            project_id=info_model.project_id,
                            registered_at=info_model.registered_at,
                            metadata=info_model.metadata,
                        )

                        # Register using parent method (no storage during load)
                        super().register_mailbox(
                            email_address=info.email_address,
                            agent_id=info.agent_id,
                            project_id=info.project_id,
                            metadata=info.metadata,
                        )

                        # Restore original registration time
                        self._mailboxes[
                            info.email_address
                        ].registered_at = info.registered_at

                        loaded_count += 1
                        logger.debug(f"Loaded mailbox: {info.email_address}")

                except Exception as e:
                    logger.error(f"Failed to load mailbox from key {key}: {e}")

            logger.info(f"Loaded {loaded_count} mailbox registrations from storage")

        finally:
            self._loading = False

    def register_mailbox(
        self,
        email_address: str,
        agent_id: str,
        project_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Register a new mailbox and persist to storage.

        Args:
            email_address: Full email address
            agent_id: Agent identifier
            project_id: Project identifier
            metadata: Optional metadata about the mailbox
        """
        # Call parent to update in-memory registry
        super().register_mailbox(email_address, agent_id, project_id, metadata)

        # Persist to storage if not loading
        if not self._loading:
            info = self._mailboxes.get(email_address)
            if info:
                asyncio.create_task(self._save_mailbox(info))

    async def _save_mailbox(self, info: MailboxInfo) -> None:
        """Save a mailbox registration to storage.

        Args:
            info: Mailbox information to save
        """
        try:
            storage_key = StorageKey(
                StorageScope.SYSTEM, "mailboxes", info.email_address
            )

            # Convert to Pydantic model for storage
            info_model = MailboxInfoModel(
                email_address=info.email_address,
                agent_id=info.agent_id,
                project_id=info.project_id,
                registered_at=info.registered_at,
                metadata=info.metadata,
            )

            await self.storage.put(storage_key, info_model, "system")
            logger.debug(f"Persisted mailbox registration: {info.email_address}")

        except Exception as e:
            logger.error(f"Failed to persist mailbox {info.email_address}: {e}")

    def unregister_mailbox(self, email_address: str) -> bool:
        """Remove a mailbox registration and delete from storage.

        Args:
            email_address: Email address to unregister

        Returns:
            True if mailbox was unregistered, False if not found
        """
        # Get info before deletion
        info = self._mailboxes.get(email_address)

        # Call parent to update in-memory registry
        result = super().unregister_mailbox(email_address)

        # Delete from storage if successful
        if result and info and not self._loading:
            asyncio.create_task(self._delete_mailbox(email_address))

        return result

    async def _delete_mailbox(self, email_address: str) -> None:
        """Delete a mailbox registration from storage.

        Args:
            email_address: Email address to delete
        """
        try:
            storage_key = StorageKey(StorageScope.SYSTEM, "mailboxes", email_address)

            await self.storage.delete(storage_key, "system")
            logger.debug(f"Deleted mailbox from storage: {email_address}")

        except Exception as e:
            logger.error(f"Failed to delete mailbox {email_address} from storage: {e}")

    def clear(self) -> None:
        """Clear all registrations (mainly for testing).

        Note: This does NOT clear storage, only in-memory state.
        Use clear_storage() to also remove from storage.
        """
        super().clear()

    async def clear_storage(self) -> None:
        """Clear all registrations from both memory and storage.

        WARNING: This permanently deletes all mailbox registrations!
        """
        # Get all mailboxes before clearing
        all_mailboxes = list(self._mailboxes.keys())

        # Clear in-memory
        super().clear()

        # Clear from storage
        for email_address in all_mailboxes:
            await self._delete_mailbox(email_address)

        logger.warning("Cleared all mailbox registrations from memory and storage")
