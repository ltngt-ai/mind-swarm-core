"""
Event Notification Service for MindSwarm.

Handles event subscriptions and notifications for agents and UI components.
"""

from typing import Dict, List, Set, Any, Callable
from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


class EventNotificationService:
    """Service for managing event subscriptions and notifications."""
    
    def __init__(self):
        """Initialize the event notification service."""
        self.subscriptions: Dict[str, Set[str]] = {}  # event_type -> set of subscriber_ids
        self.subscribers: Dict[str, Dict[str, Any]] = {}  # subscriber_id -> subscriber info
        self.callbacks: Dict[str, Callable] = {}  # subscriber_id -> callback function
    
    def subscribe(self, subscriber_id: str, event_types, callback: Callable = None):
        """Subscribe to event types."""
        # Handle both string and list inputs
        if isinstance(event_types, str):
            event_types = [event_types]
        elif not isinstance(event_types, list):
            event_types = list(event_types)
            
        self.subscribers[subscriber_id] = {
            "event_types": event_types,
            "callback": callback
        }
        
        if callback:
            self.callbacks[subscriber_id] = callback
        
        for event_type in event_types:
            if event_type not in self.subscriptions:
                self.subscriptions[event_type] = set()
            self.subscriptions[event_type].add(subscriber_id)
        
        logger.info(f"Subscribed {subscriber_id} to events: {event_types}")
    
    def unsubscribe(self, subscriber_id: str):
        """Unsubscribe from all events."""
        if subscriber_id not in self.subscribers:
            return 0
        
        # Count the number of events we're unsubscribing from
        removed_count = len(self.subscribers[subscriber_id].get("event_types", []))
        
        # Remove from all event type subscriptions
        for event_type, subscribers in self.subscriptions.items():
            subscribers.discard(subscriber_id)
        
        # Clean up empty subscription sets
        self.subscriptions = {
            event_type: subscribers 
            for event_type, subscribers in self.subscriptions.items() 
            if subscribers
        }
        
        # Remove subscriber info
        del self.subscribers[subscriber_id]
        if subscriber_id in self.callbacks:
            del self.callbacks[subscriber_id]
        
        logger.info(f"Unsubscribed {subscriber_id} from all events")
        return removed_count
    
    def notify(self, event_type: str, event_data: Dict[str, Any]):
        """Notify all subscribers of an event."""
        if event_type not in self.subscriptions:
            return
        
        for subscriber_id in self.subscriptions[event_type]:
            if subscriber_id in self.callbacks:
                try:
                    self.callbacks[subscriber_id](event_type, event_data)
                except Exception as e:
                    logger.error(f"Error notifying subscriber {subscriber_id}: {e}")
        
        logger.debug(f"Notified {len(self.subscriptions[event_type])} subscribers of {event_type}")
    
    def get_subscription_count(self) -> int:
        """Get the total number of active subscriptions."""
        return len(self.subscribers)


# Global service instance
_event_notification_service = None


def get_event_notification_service() -> EventNotificationService:
    """Get the global event notification service instance."""
    global _event_notification_service
    if _event_notification_service is None:
        _event_notification_service = EventNotificationService()
    return _event_notification_service