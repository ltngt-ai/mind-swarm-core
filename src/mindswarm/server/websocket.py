"""
WebSocket server infrastructure for MindSwarm.

This module provides the core WebSocket handling infrastructure
that enables real-time agent communication via RFC2822 mail protocol.
"""

import asyncio
import json
import uuid
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict, Optional, Set

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from mindswarm.core import get_logger


logger = get_logger(__name__)


class WebSocketMessage(BaseModel):
    """Base model for WebSocket messages."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    type: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any] = Field(default_factory=dict)


class ConnectionInfo(BaseModel):
    """Information about a WebSocket connection."""
    connection_id: str
    connected_at: datetime = Field(default_factory=datetime.utcnow)
    authenticated: bool = False
    user_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class WebSocketHandler(ABC):
    """Abstract base class for WebSocket message handlers."""
    
    @abstractmethod
    async def handle_message(
        self,
        websocket: WebSocket,
        connection: ConnectionInfo,
        message: WebSocketMessage
    ) -> None:
        """Handle an incoming WebSocket message.
        
        Args:
            websocket: The WebSocket connection
            connection: Information about the connection
            message: The incoming message
        """
        pass
    
    @abstractmethod
    def get_message_types(self) -> Set[str]:
        """Get the message types this handler can process.
        
        Returns:
            Set of message type strings
        """
        pass


class WebSocketManager:
    """Manages WebSocket connections and message routing."""
    
    def __init__(self):
        """Initialize the WebSocket manager."""
        self.connections: Dict[str, WebSocket] = {}
        self.connection_info: Dict[str, ConnectionInfo] = {}
        self.handlers: Dict[str, WebSocketHandler] = {}
        self._lock = asyncio.Lock()
    
    async def connect(self, websocket: WebSocket) -> ConnectionInfo:
        """Accept a new WebSocket connection.
        
        Args:
            websocket: The WebSocket connection to accept
            
        Returns:
            Connection information
        """
        await websocket.accept()
        
        connection_id = str(uuid.uuid4())
        connection = ConnectionInfo(connection_id=connection_id)
        
        async with self._lock:
            self.connections[connection_id] = websocket
            self.connection_info[connection_id] = connection
        
        logger.info(
            "WebSocket connection established",
            connection_id=connection_id
        )
        
        return connection
    
    async def disconnect(self, connection_id: str) -> None:
        """Disconnect a WebSocket connection.
        
        Args:
            connection_id: ID of the connection to disconnect
        """
        async with self._lock:
            if connection_id in self.connections:
                del self.connections[connection_id]
            if connection_id in self.connection_info:
                del self.connection_info[connection_id]
        
        logger.info(
            "WebSocket connection closed",
            connection_id=connection_id
        )
    
    def register_handler(self, handler: WebSocketHandler) -> None:
        """Register a message handler.
        
        Args:
            handler: The handler to register
        """
        for message_type in handler.get_message_types():
            self.handlers[message_type] = handler
            logger.debug(
                "Registered WebSocket handler",
                message_type=message_type,
                handler=handler.__class__.__name__
            )
    
    async def send_message(
        self,
        connection_id: str,
        message: WebSocketMessage
    ) -> bool:
        """Send a message to a specific connection.
        
        Args:
            connection_id: ID of the connection
            message: Message to send
            
        Returns:
            True if sent successfully, False otherwise
        """
        websocket = self.connections.get(connection_id)
        if not websocket:
            return False
        
        try:
            await websocket.send_json(message.model_dump(mode="json"))
            return True
        except Exception as e:
            logger.error(
                "Failed to send WebSocket message",
                connection_id=connection_id,
                error=str(e)
            )
            return False
    
    async def broadcast_message(
        self,
        message: WebSocketMessage,
        exclude: Optional[Set[str]] = None
    ) -> int:
        """Broadcast a message to all connections.
        
        Args:
            message: Message to broadcast
            exclude: Set of connection IDs to exclude
            
        Returns:
            Number of connections the message was sent to
        """
        exclude = exclude or set()
        sent_count = 0
        
        for connection_id in list(self.connections.keys()):
            if connection_id not in exclude:
                if await self.send_message(connection_id, message):
                    sent_count += 1
        
        return sent_count
    
    async def handle_message(
        self,
        websocket: WebSocket,
        connection: ConnectionInfo,
        raw_message: str
    ) -> None:
        """Handle an incoming message from a WebSocket.
        
        Args:
            websocket: The WebSocket connection
            connection: Connection information
            raw_message: Raw message string
        """
        try:
            # Parse the message
            data = json.loads(raw_message)
            message = WebSocketMessage(**data)
            
            # Find and invoke the appropriate handler
            handler = self.handlers.get(message.type)
            if handler:
                await handler.handle_message(websocket, connection, message)
            else:
                logger.warning(
                    "No handler for WebSocket message type",
                    message_type=message.type,
                    connection_id=connection.connection_id
                )
                
                # Send error response
                error_message = WebSocketMessage(
                    type="error",
                    data={
                        "error": f"Unknown message type: {message.type}",
                        "original_message_id": message.id
                    }
                )
                await self.send_message(connection.connection_id, error_message)
                
        except json.JSONDecodeError as e:
            logger.error(
                "Invalid JSON in WebSocket message",
                connection_id=connection.connection_id,
                error=str(e)
            )
            
            error_message = WebSocketMessage(
                type="error",
                data={"error": "Invalid JSON format"}
            )
            await self.send_message(connection.connection_id, error_message)
            
        except Exception as e:
            logger.error(
                "Error handling WebSocket message",
                connection_id=connection.connection_id,
                error=str(e),
                exc_info=True
            )
            
            error_message = WebSocketMessage(
                type="error",
                data={"error": "Internal server error"}
            )
            await self.send_message(connection.connection_id, error_message)
    
    async def run_connection(self, websocket: WebSocket) -> None:
        """Run a WebSocket connection until it disconnects.
        
        Args:
            websocket: The WebSocket connection
        """
        connection = await self.connect(websocket)
        
        try:
            while True:
                # Receive message
                raw_message = await websocket.receive_text()
                
                # Handle the message
                await self.handle_message(websocket, connection, raw_message)
                
        except WebSocketDisconnect:
            logger.info(
                "WebSocket disconnected",
                connection_id=connection.connection_id
            )
        except Exception as e:
            logger.error(
                "WebSocket error",
                connection_id=connection.connection_id,
                error=str(e),
                exc_info=True
            )
        finally:
            await self.disconnect(connection.connection_id)


# Global WebSocket manager instance
_websocket_manager: Optional[WebSocketManager] = None


def get_websocket_manager() -> WebSocketManager:
    """Get the global WebSocket manager instance."""
    global _websocket_manager
    if _websocket_manager is None:
        _websocket_manager = WebSocketManager()
    return _websocket_manager


# Alias for backward compatibility
ConnectionManager = WebSocketManager