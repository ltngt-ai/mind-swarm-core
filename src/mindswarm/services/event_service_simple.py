"""
Simple Event Service for MindSwarm.

Provides basic event handling without complex subscriptions.
"""

from typing import Dict, Any
from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


class EventService:
    """Simple event service for agent communication."""
    
    def __init__(self):
        """Initialize the event service."""
        self.events = []
    
    async def emit_event(self, event_type: str, data: Dict[str, Any]):
        """Emit a simple event."""
        event = {
            "type": event_type,
            "data": data,
            "timestamp": "now"  # Simplified
        }
        self.events.append(event)
        logger.info(f"Emitted event: {event_type}")
    
    def get_events(self):
        """Get all events."""
        return self.events