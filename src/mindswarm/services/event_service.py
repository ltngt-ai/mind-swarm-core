"""
Event service for managing subscriptions and distributing events.
Handles event history, filtering, and WebSocket distribution.
"""

from typing import Dict, List, Optional, Set, Any
from datetime import datetime, timezone
import asyncio
import logging
from collections import deque, defaultdict
import json

from fastapi import WebSocket

# Note: Event models need to be created or imported from correct location
# from mindswarm.server.models.event import (
#     EventSubscription, EventSubscriptionCreate, EnhancedEvent,
#     EventFilters, EventContext, EventMetadata, SuggestedAction,
#     EventHistoryRequest, EventHistoryResponse
# )


logger = logging.getLogger(__name__)


class EventService:
    """Service for managing events and subscriptions."""
    
    def __init__(self, max_history: int = 10000):
        """Initialize event service."""
        self.subscriptions: Dict[str, EventSubscription] = {}
        self.event_history: deque = deque(maxlen=max_history)
        self.websocket_connections: Dict[str, WebSocket] = {}
        self.subscription_by_connection: Dict[str, Set[str]] = defaultdict(set)
        self._event_lock = asyncio.Lock()
        
        # Event type registry for validation
        self.valid_event_types = {
            "workspace.created", "workspace.updated", "workspace.deleted", "workspace.switched",
            "project.created", "project.updated", "project.deleted", "project.archived",
            "task.created", "task.assigned", "task.started", "task.progress", 
            "task.completed", "task.failed", "task.blocked", "task.unblocked",
            "agent.created", "agent.started", "agent.sleeping", "agent.woken", "agent.deleted",
            "git.commit", "git.push", "git.conflict", "git.merge", "git.branch_created",
            "system.error", "system.warning", "system.info"
        }
    
    async def subscribe(
        self, 
        subscription_data: EventSubscriptionCreate,
        connection_id: Optional[str] = None,
        websocket: Optional[WebSocket] = None
    ) -> EventSubscription:
        """Create or update an event subscription."""
        # Validate event types
        for event_type in subscription_data.event_types:
            if not self._is_valid_event_type(event_type):
                raise ValueError(f"Invalid event type: {event_type}")
        
        # Create or update subscription
        subscription = EventSubscription.create_from_data(
            subscription_data,
            connection_id=connection_id
        )
        
        async with self._event_lock:
            self.subscriptions[subscription.subscription_id] = subscription
            
            # Track connection if provided
            if connection_id and websocket:
                self.websocket_connections[connection_id] = websocket
                self.subscription_by_connection[connection_id].add(subscription.subscription_id)
            
            # Send historical events if requested
            historical_events = []
            if subscription_data.options and subscription_data.options.include_historical:
                count = subscription_data.options.historical_count
                historical_events = await self._get_historical_events(
                    subscription.event_types,
                    subscription.filters,
                    count
                )
        
        # Return subscription with historical events
        result = subscription.model_dump()
        if historical_events:
            result["historical_events"] = [e.model_dump() for e in historical_events]
        
        return subscription
    
    async def unsubscribe(self, subscription_id: str) -> Dict[str, Any]:
        """Remove an event subscription."""
        async with self._event_lock:
            if subscription_id not in self.subscriptions:
                raise ValueError(f"Subscription not found: {subscription_id}")
            
            subscription = self.subscriptions[subscription_id]
            del self.subscriptions[subscription_id]
            
            # Clean up connection tracking
            if subscription.connection_id:
                self.subscription_by_connection[subscription.connection_id].discard(subscription_id)
                
                # Remove connection if no more subscriptions
                if not self.subscription_by_connection[subscription.connection_id]:
                    del self.subscription_by_connection[subscription.connection_id]
                    if subscription.connection_id in self.websocket_connections:
                        del self.websocket_connections[subscription.connection_id]
        
        return {
            "success": True,
            "subscription_id": subscription_id,
            "unsubscribed_at": datetime.now(timezone.utc).isoformat()
        }
    
    async def list_subscriptions(self, active_only: bool = True) -> Dict[str, Any]:
        """List all subscriptions."""
        subscriptions = []
        
        async with self._event_lock:
            for sub in self.subscriptions.values():
                if active_only and sub.status != "active":
                    continue
                subscriptions.append(sub.model_dump())
        
        return {
            "subscriptions": subscriptions,
            "total": len(subscriptions)
        }
    
    async def get_event_history(self, request: EventHistoryRequest) -> EventHistoryResponse:
        """Get historical events with filtering."""
        matching_events = []
        
        async with self._event_lock:
            # Filter events
            for event in self.event_history:
                # Time filters
                if request.since and event.timestamp < request.since:
                    continue
                if request.until and event.timestamp > request.until:
                    continue
                
                # Event type filters
                if request.event_types:
                    if not event.matches_event_types(request.event_types):
                        continue
                
                # Context filters
                if request.filters:
                    if not event.matches_filters(request.filters):
                        continue
                
                matching_events.append(event)
        
        # Apply pagination
        total = len(matching_events)
        start = request.offset
        end = start + request.limit
        paginated_events = matching_events[start:end]
        
        # Get oldest and newest
        oldest_event = None
        newest_event = None
        if matching_events:
            oldest_event = min(e.timestamp for e in matching_events).isoformat()
            newest_event = max(e.timestamp for e in matching_events).isoformat()
        
        return EventHistoryResponse(
            events=paginated_events,
            total=total,
            has_more=end < total,
            oldest_event=oldest_event,
            newest_event=newest_event
        )
    
    async def emit_event(self, event: EnhancedEvent) -> None:
        """Emit an event to all matching subscriptions."""
        async with self._event_lock:
            # Add to history
            self.event_history.append(event)
            
            # Find matching subscriptions
            for sub_id, subscription in self.subscriptions.items():
                if subscription.status != "active":
                    continue
                
                # Check if event matches subscription
                if not event.matches_event_types(subscription.event_types):
                    continue
                
                if not event.matches_filters(subscription.filters):
                    continue
                
                # Update subscription stats
                subscription.events_received += 1
                subscription.last_event_at = event.timestamp
                
                # Send via WebSocket if connected
                if subscription.connection_id:
                    await self._send_to_websocket(
                        subscription.connection_id,
                        {
                            "type": "event",
                            "subscription_id": subscription.subscription_id,
                            "event": event.model_dump()
                        }
                    )
        
        logger.info(f"Emitted event {event.event_id} of type {event.event_type}")
    
    async def create_and_emit_event(
        self,
        event_type: str,
        source: str,
        description: str,
        context: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        details: Optional[str] = None
    ) -> EnhancedEvent:
        """Helper to create and emit an event."""
        # Build context
        event_context = EventContext(**(context or {}))
        
        # Build metadata
        event_metadata = EventMetadata(**(metadata or {}))
        
        # Create event
        event = EnhancedEvent(
            event_type=event_type,
            source=source,
            description=description,
            context=event_context,
            data=data or {},
            metadata=event_metadata,
            details=details
        )
        
        # Emit it
        await self.emit_event(event)
        
        return event
    
    async def emit_workspace_event(
        self,
        event_type: str,
        workspace_id: str,
        workspace_name: str,
        description: str,
        data: Optional[Dict[str, Any]] = None
    ) -> EnhancedEvent:
        """Emit a workspace-related event."""
        return await self.create_and_emit_event(
            event_type=f"workspace.{event_type}",
            source="system",
            description=description,
            context={
                "workspace_id": workspace_id,
                "workspace_name": workspace_name
            },
            data=data,
            metadata={
                "affects": [workspace_id],
                "severity": "info"
            }
        )
    
    async def emit_project_event(
        self,
        event_type: str,
        project_id: str,
        project_name: str,
        workspace_id: Optional[str] = None,
        description: str = "",
        data: Optional[Dict[str, Any]] = None,
        severity: str = "info"
    ) -> EnhancedEvent:
        """Emit a project-related event."""
        return await self.create_and_emit_event(
            event_type=f"project.{event_type}",
            source="system",
            description=description,
            context={
                "project_id": project_id,
                "project_name": project_name,
                "workspace_id": workspace_id
            },
            data=data,
            metadata={
                "affects": [project_id],
                "severity": severity
            }
        )
    
    async def emit_task_event(
        self,
        event_type: str,
        task_id: str,
        project_id: str,
        description: str,
        agent_id: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None,
        severity: str = "info"
    ) -> EnhancedEvent:
        """Emit a task-related event."""
        context = {
            "task_id": task_id,
            "project_id": project_id
        }
        if agent_id:
            context["agent_id"] = agent_id
        
        return await self.create_and_emit_event(
            event_type=f"task.{event_type}",
            source="system",
            description=description,
            context=context,
            data=data,
            metadata={
                "affects": [task_id, project_id],
                "severity": severity
            }
        )
    
    async def emit_agent_event(
        self,
        event_type: str,
        agent_id: str,
        agent_name: str,
        project_id: Optional[str] = None,
        description: str = "",
        data: Optional[Dict[str, Any]] = None
    ) -> EnhancedEvent:
        """Emit an agent-related event."""
        context = {
            "agent_id": agent_id,
            "agent_name": agent_name
        }
        if project_id:
            context["project_id"] = project_id
        
        return await self.create_and_emit_event(
            event_type=f"agent.{event_type}",
            source="agent",
            description=description,
            context=context,
            data=data,
            metadata={
                "affects": [agent_id],
                "severity": "info"
            }
        )
    
    async def emit_system_event(
        self,
        severity: str,
        description: str,
        details: Optional[str] = None,
        data: Optional[Dict[str, Any]] = None,
        suggested_actions: Optional[List[Dict[str, Any]]] = None
    ) -> EnhancedEvent:
        """Emit a system-level event."""
        actions = []
        if suggested_actions:
            actions = [SuggestedAction(**action) for action in suggested_actions]
        
        return await self.create_and_emit_event(
            event_type=f"system.{severity}",
            source="system",
            description=description,
            details=details,
            data=data,
            metadata={
                "severity": severity,
                "is_actionable": bool(actions),
                "suggested_actions": [a.model_dump() for a in actions]
            }
        )
    
    def _is_valid_event_type(self, event_type: str) -> bool:
        """Check if event type is valid."""
        # Check exact match
        if event_type in self.valid_event_types:
            return True
        
        # Check wildcard patterns
        if event_type.endswith("*"):
            prefix = event_type[:-1]
            return any(t.startswith(prefix) for t in self.valid_event_types)
        
        return False
    
    async def _get_historical_events(
        self,
        event_types: List[str],
        filters: EventFilters,
        count: int
    ) -> List[EnhancedEvent]:
        """Get historical events matching criteria."""
        matching = []
        
        # Iterate backwards through history
        for event in reversed(self.event_history):
            if event.matches_event_types(event_types) and event.matches_filters(filters):
                matching.append(event)
                if len(matching) >= count:
                    break
        
        # Return in chronological order
        return list(reversed(matching))
    
    async def _send_to_websocket(self, connection_id: str, message: Dict[str, Any]) -> None:
        """Send message to WebSocket connection."""
        websocket = self.websocket_connections.get(connection_id)
        if websocket:
            try:
                await websocket.send_text(json.dumps(message))
            except Exception as e:
                logger.error(f"Failed to send to WebSocket {connection_id}: {e}")
                # Clean up dead connection
                await self._cleanup_connection(connection_id)
    
    async def _cleanup_connection(self, connection_id: str) -> None:
        """Clean up a dead WebSocket connection."""
        # Remove all subscriptions for this connection
        subscription_ids = list(self.subscription_by_connection.get(connection_id, []))
        for sub_id in subscription_ids:
            if sub_id in self.subscriptions:
                del self.subscriptions[sub_id]
        
        # Remove connection tracking
        if connection_id in self.subscription_by_connection:
            del self.subscription_by_connection[connection_id]
        if connection_id in self.websocket_connections:
            del self.websocket_connections[connection_id]
    
    async def handle_websocket_disconnect(self, connection_id: str) -> None:
        """Handle WebSocket disconnection."""
        async with self._event_lock:
            await self._cleanup_connection(connection_id)