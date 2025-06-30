"""
MindSwarm Server Infrastructure.

This module provides the core server components:
- WebSocket server for agent communication
- Authentication middleware
- Connection management
- Message routing
"""

from .auth_middleware import WebSocketAuthMiddleware
from .main import MindSwarmServer, create_app
from .websocket import ConnectionManager, WebSocketHandler

__all__ = [
    "WebSocketAuthMiddleware",
    "ConnectionManager",
    "WebSocketHandler",
    "MindSwarmServer",
    "create_app",
]
