"""
Simple Event Service for Mind-Swarm.

Provides basic event handling without complex subscriptions.
"""

from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class EventService:
    """Simple event service for agent communication."""

    def __init__(self) -> None:
        """Initialize the event service."""
        self.events: list[dict[str, Any]] = []

    async def emit_event(self, event_type: str, data: dict[str, Any]) -> None:
        """Emit a simple event."""
        event = {"type": event_type, "data": data, "timestamp": "now"}  # Simplified
        self.events.append(event)
        logger.info(f"Emitted event: {event_type}")

    def get_events(self) -> list[dict[str, Any]]:
        """Get all events."""
        return self.events
