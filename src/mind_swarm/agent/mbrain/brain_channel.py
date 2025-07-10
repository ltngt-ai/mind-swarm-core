"""Brain communication channel for M-brain architecture.

Enables brains to communicate directly without going through the executor.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class BrainMessage:
    """Message between brains."""

    from_brain: str
    to_brain: str
    message_type: str  # query, response, notification
    content: dict[str, Any]
    timestamp: datetime
    correlation_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "from_brain": self.from_brain,
            "to_brain": self.to_brain,
            "message_type": self.message_type,
            "content": self.content,
            "timestamp": self.timestamp.isoformat(),
            "correlation_id": self.correlation_id,
        }


class BrainChannel:
    """Communication channel between brains."""

    def __init__(self) -> None:
        """Initialize brain channel."""
        self._queues: dict[str, asyncio.Queue] = {}
        self._message_history: list[BrainMessage] = []
        self._subscribers: dict[str, list[Callable]] = {}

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
        message_type: str,
        content: dict[str, Any],
        correlation_id: str | None = None,
    ) -> None:
        """Send a message from one brain to another."""
        message = BrainMessage(
            from_brain=from_brain,
            to_brain=to_brain,
            message_type=message_type,
            content=content,
            timestamp=datetime.now(),
            correlation_id=correlation_id,
        )

        # Store in history
        self._message_history.append(message)

        # Put in target brain's queue
        if to_brain in self._queues:
            await self._queues[to_brain].put(message)
            logger.debug(
                f"Message sent: {from_brain} -> {to_brain} "
                f"({message_type}): {list(content.keys())}"
            )
        else:
            logger.warning(f"Target brain '{to_brain}' not registered")

        # Notify subscribers
        await self._notify_subscribers(message)

    async def receive_message(
        self,
        brain_name: str,
        timeout: float | None = None,
    ) -> BrainMessage | None:
        """Receive a message for a brain."""
        if brain_name not in self._queues:
            logger.warning(f"Brain '{brain_name}' not registered")
            return None

        try:
            if timeout:
                message: BrainMessage = await asyncio.wait_for(
                    self._queues[brain_name].get(), timeout=timeout
                )
            else:
                message = await self._queues[brain_name].get()

            logger.debug(
                f"Message received by '{brain_name}': "
                f"from {message.from_brain} ({message.message_type})"
            )
            return message

        except asyncio.TimeoutError:
            return None

    async def query_brain(
        self,
        from_brain: str,
        to_brain: str,
        query: dict[str, Any],
        timeout: float = 30.0,
    ) -> dict[str, Any] | None:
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
            if message and message.correlation_id == correlation_id:
                return message.content

        logger.warning(
            f"Timeout waiting for response from '{to_brain}' "
            f"(correlation_id: {correlation_id})"
        )
        return None

    def get_message_history(
        self,
        brain_name: str | None = None,
        message_type: str | None = None,
        limit: int = 100,
    ) -> list[BrainMessage]:
        """Get message history with optional filters."""
        messages = self._message_history

        # Filter by brain
        if brain_name:
            messages = [
                m
                for m in messages
                if m.from_brain == brain_name or m.to_brain == brain_name
            ]

        # Filter by type
        if message_type:
            messages = [m for m in messages if m.message_type == message_type]

        # Return limited results
        return messages[-limit:]

    def subscribe(self, callback: Callable) -> None:
        """Subscribe to all messages."""
        if "all" not in self._subscribers:
            self._subscribers["all"] = []
        self._subscribers["all"].append(callback)

    def subscribe_to_brain(self, brain_name: str, callback: Callable) -> None:
        """Subscribe to messages for a specific brain."""
        if brain_name not in self._subscribers:
            self._subscribers[brain_name] = []
        self._subscribers[brain_name].append(callback)

    async def _notify_subscribers(self, message: BrainMessage) -> None:
        """Notify subscribers of a new message."""
        # Notify brain-specific subscribers
        for callback in self._subscribers.get(message.to_brain, []):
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
