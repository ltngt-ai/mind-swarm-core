"""Brain communication channel for M-brain architecture.

Enables brains to communicate directly without going through the executor.
"""

import asyncio
from collections.abc import Callable
from typing import Literal

from mind_swarm.core.logging import get_logger

from .types import BrainMessage as BrainMessageType
from .types import BrainMessageContent

logger = get_logger(__name__)


class BrainChannel:
    """Communication channel between brains."""

    def __init__(self) -> None:
        """Initialize brain channel."""
        self._queues: dict[str, asyncio.Queue[BrainMessageType]] = {}
        self._message_history: list[BrainMessageType] = []
        self._subscribers: dict[str, list[Callable[[BrainMessageType], None]]] = {}

    def register_brain(self, brain_name: str) -> None:
        """Register a brain with the channel."""
        if brain_name not in self._queues:
            self._queues[brain_name] = asyncio.Queue()
            logger.info(f"Registered brain '{brain_name}' with channel")

    def unregister_brain(self, brain_name: str) -> None:
        """Unregister a brain from the channel."""
        if brain_name in self._queues:
            del self._queues[brain_name]
            logger.info(f"Unregistered brain '{brain_name}' from channel")

    async def send_message(
        self,
        from_brain: str,
        to_brain: str,
        message_type: Literal["query", "response", "notification"],
        content: BrainMessageContent,
        correlation_id: str | None = None,
    ) -> None:
        """Send a message from one brain to another."""
        import uuid

        message: BrainMessageType = {
            "message_type": message_type,
            "content": content,
            "source_brain": from_brain,
            "target_brain": to_brain,
            "correlation_id": correlation_id or str(uuid.uuid4()),
        }

        # Store in history
        self._message_history.append(message)

        # Put in target brain's queue
        if to_brain in self._queues:
            await self._queues[to_brain].put(message)
            logger.debug(
                f"Message sent: {from_brain} -> {to_brain} " f"({message_type})"
            )
        else:
            logger.warning(f"Target brain '{to_brain}' not registered")

        # Notify subscribers
        await self._notify_subscribers(message)

    async def receive_message(
        self,
        brain_name: str,
        timeout: float | None = None,
    ) -> BrainMessageType | None:
        """Receive a message for a brain."""
        if brain_name not in self._queues:
            logger.warning(f"Brain '{brain_name}' not registered")
            return None

        try:
            if timeout:
                message: BrainMessageType = await asyncio.wait_for(
                    self._queues[brain_name].get(), timeout=timeout
                )
            else:
                message = await self._queues[brain_name].get()

            logger.debug(
                f"Message received by '{brain_name}': "
                f"from {message['source_brain']} ({message['message_type']})"
            )
            return message

        except asyncio.TimeoutError:
            return None

    async def query_brain(
        self,
        from_brain: str,
        to_brain: str,
        query: BrainMessageContent,
        timeout: float = 30.0,
    ) -> BrainMessageContent | None:
        """Send a query and wait for response."""
        import uuid

        correlation_id = str(uuid.uuid4())

        # Send query
        await self.send_message(
            from_brain=from_brain,
            to_brain=to_brain,
            message_type="query",
            content=query,
            correlation_id=correlation_id,
        )

        # Wait for response with matching correlation_id
        start_time = asyncio.get_event_loop().time()
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            message = await self.receive_message(from_brain, timeout=1.0)
            if message and message["correlation_id"] == correlation_id:
                return message["content"]

        logger.warning(
            f"Timeout waiting for response from '{to_brain}' "
            f"(correlation_id: {correlation_id})"
        )
        return None

    def get_message_history(
        self,
        brain_name: str | None = None,
        message_type: Literal["query", "response", "notification"] | None = None,
        limit: int = 100,
    ) -> list[BrainMessageType]:
        """Get message history with optional filters."""
        messages = self._message_history

        # Filter by brain
        if brain_name:
            messages = [
                m
                for m in messages
                if m["source_brain"] == brain_name or m["target_brain"] == brain_name
            ]

        # Filter by type
        if message_type:
            messages = [m for m in messages if m["message_type"] == message_type]

        # Return limited results
        return messages[-limit:]

    def subscribe(self, callback: Callable[[BrainMessageType], None]) -> None:
        """Subscribe to all messages."""
        if "all" not in self._subscribers:
            self._subscribers["all"] = []
        self._subscribers["all"].append(callback)

    def subscribe_to_brain(
        self, brain_name: str, callback: Callable[[BrainMessageType], None]
    ) -> None:
        """Subscribe to messages for a specific brain."""
        if brain_name not in self._subscribers:
            self._subscribers[brain_name] = []
        self._subscribers[brain_name].append(callback)

    async def _notify_subscribers(self, message: BrainMessageType) -> None:
        """Notify subscribers of a new message."""
        # Notify brain-specific subscribers
        for callback in self._subscribers.get(message["target_brain"] or "", []):
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(message)
                else:
                    callback(message)
            except Exception as e:
                logger.error(f"Subscriber callback error: {e}")

        # Notify general subscribers
        for callback in self._subscribers.get("all", []):
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(message)
                else:
                    callback(message)
            except Exception as e:
                logger.error(f"Subscriber callback error: {e}")

    def clear_history(self) -> None:
        """Clear message history."""
        self._message_history.clear()
        logger.info("Message history cleared")
