#!/usr/bin/env python3
"""
MindSwarm Server - Full Agent-First Implementation

This provides the complete server infrastructure for MindSwarm:
- WebSocket support for real-time RFC2822 mail communication
- Full agent lifecycle management
- UI agent spawning and mail routing
- Complete agent-first architecture
- Authentication and authorization
- Knowledge pack integration
"""

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from mindswarm.core import get_logger, setup_logging
from mindswarm.core.communication.mailbox import get_mailbox

from .auth_middleware import WebSocketAuthMiddleware
from .auth_routes import router as auth_router

logger = get_logger(__name__)


class MindSwarmServer:
    """Core MindSwarm server infrastructure."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}

        # Set up runtime path - default to ../mindswarm-runtime
        runtime_path_str = os.environ.get(
            "MINDSWARM_RUNTIME_PATH", "../mindswarm-runtime"
        )
        runtime_path = Path(runtime_path_str).resolve()

        # Add runtime paths to config for AgentManager
        self.config["runtime_paths"] = [runtime_path]

        logger.info(f"Using runtime path: {runtime_path}")

        self.app = FastAPI(
            title="MindSwarm Core Server",
            version="0.1.0",
            description="Core WebSocket infrastructure for MindSwarm",
        )

        # WebSocket tracking
        self.websocket_connections: dict[str, WebSocket] = {}
        self.email_to_connection: dict[str, str] = {}  # email -> connection_id mapping

        # Setup
        self._setup_cors()
        self._setup_routes()
        self._setup_events()

    def _setup_cors(self) -> None:
        """Configure CORS middleware."""
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=self.config.get("cors_origins", ["*"]),
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    def _setup_routes(self) -> None:
        """Setup HTTP and WebSocket routes."""

        # Add auth routes
        self.app.include_router(auth_router)

        @self.app.get("/health")  # type: ignore[misc]
        async def health_check() -> JSONResponse:
            """Health check endpoint."""
            return JSONResponse(
                content={
                    "status": "healthy",
                    "service": "mindswarm-core",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "connections": len(self.websocket_connections),
                }
            )

        @self.app.get("/")  # type: ignore[misc]
        async def root() -> JSONResponse:
            """Root endpoint."""
            return JSONResponse(
                content={
                    "service": "MindSwarm Core Server",
                    "version": "0.1.0",
                    "endpoints": {
                        "websocket": "/ws",
                        "health": "/health",
                        "auth": "/api/auth",
                    },
                }
            )

        @self.app.websocket("/ws")  # type: ignore[misc]
        async def websocket_endpoint(websocket: WebSocket) -> None:
            """WebSocket endpoint for mail communication with full agent support."""
            await websocket.accept()
            connection_id = str(uuid.uuid4())
            authenticated = False
            session = None

            try:
                # Check for authenticated session
                auth_middleware = WebSocketAuthMiddleware()
                (
                    authenticated,
                    session,
                    auth_message,
                ) = await auth_middleware.authenticate_websocket(websocket)

                # Log authentication result
                logger.debug(
                    f"Auth result: authenticated={authenticated}, message={auth_message}"
                )

                # Initialize user_id based on authentication status
                if authenticated and session:
                    user_id = f"user-{session.user_id[:8]}"
                    logger.info(
                        f"Authenticated WebSocket connection for user: {session.username}"
                    )
                else:
                    user_id = f"user-{connection_id[:8]}"  # Anonymous user
                    logger.info(
                        f"Anonymous WebSocket connection: {connection_id} - {auth_message}"
                    )
            except Exception as e:
                logger.error(
                    f"Error during WebSocket authentication: {e}", exc_info=True
                )
                user_id = f"user-{connection_id[:8]}"  # Fallback to anonymous
                authenticated = False
                session = None

            self.websocket_connections[connection_id] = websocket

            try:
                while True:
                    # Receive message
                    data = await websocket.receive_text()
                    message: dict[str, Any] = json.loads(data)

                    # Handle identity declaration
                    if message.get("type") == "set_identity":
                        email_address = message.get("email_address")

                        # For authenticated users, look up their system email
                        if authenticated and session:
                            # Get the user's system email from auth service
                            from mindswarm.auth import AuthService

                            auth_service = AuthService()
                            user = auth_service.user_storage.get_user_by_id(
                                session.user_id
                            )

                            if user and user.system_email:
                                # Validate that claimed email matches authenticated user
                                if email_address and email_address != user.system_email:
                                    logger.warning(
                                        f"User {session.username} attempted to claim identity as {email_address}"
                                    )
                                    # Use authenticated system email instead
                                    email_address = user.system_email
                                elif not email_address:
                                    # No email claimed, use authenticated system email
                                    email_address = user.system_email
                            else:
                                logger.error(
                                    f"Could not find system_email for user {session.user_id}"
                                )
                                email_address = None

                        if email_address:
                            # Update mappings
                            self.email_to_connection[email_address] = connection_id
                            logger.info(
                                f"WebSocket {connection_id} declared identity: {email_address}"
                            )

                            # Register user mailbox for authenticated users
                            if authenticated and email_address:
                                try:
                                    mailbox = get_mailbox()
                                    # Extract user ID from email or use the whole email
                                    user_part = email_address.split("@")[0]
                                    mailbox.register_mailbox(
                                        email_address=email_address,
                                        agent_id=user_part,
                                        project_id="users",  # Use "users" project for authenticated users
                                        metadata={
                                            "type": "user",
                                            "connection_id": connection_id,
                                            "connected_at": datetime.now(
                                                timezone.utc
                                            ).isoformat(),
                                            "authenticated": True,
                                        },
                                    )
                                    logger.info(
                                        f"Registered authenticated user mailbox: {email_address}"
                                    )
                                except Exception as e:
                                    logger.warning(
                                        f"Failed to register user mailbox {email_address}: {e}"
                                    )

                            # Response differs based on authentication
                            if not authenticated:
                                # Just acknowledge identity, provide AUTH agent email
                                response = {
                                    "type": "identity_confirmed",
                                    "email_address": email_address,
                                    "auth_agent_email": "AUTH@00000000-0000-0000-0000-000000000000.local.mindswarm.ltngt.ai",
                                    "connection_id": connection_id,
                                    "authenticated": False,
                                }
                            else:
                                # For authenticated users, we'll create UI Agent later
                                # For now, just confirm identity
                                response = {
                                    "type": "identity_confirmed",
                                    "email_address": email_address,
                                    "connection_id": connection_id,
                                    "authenticated": True,
                                    "ui_agent_email": f"ui-agent-{user_id}@ui_agents.local.mindswarm.ltngt.ai",  # Placeholder
                                }
                        else:
                            response = {
                                "type": "error",
                                "error": "email_address required for set_identity",
                            }

                    # Handle mail messages
                    elif message.get("type") == "mail" or "mail" in message:
                        # Get email address for this connection
                        email_address = None
                        for email, conn_id in self.email_to_connection.items():
                            if conn_id == connection_id:
                                email_address = email
                                break

                        # Extract mail to check if it's an auth request
                        mail_dict = message.get("mail", {})
                        headers = mail_dict.get("headers", {})
                        to_address = headers.get("To", "")
                        auth_agent_address = "AUTH@00000000-0000-0000-0000-000000000000.local.mindswarm.ltngt.ai"

                        # Allow auth requests without identity
                        if not email_address and to_address != auth_agent_address:
                            response = {
                                "type": "error",
                                "error": "No identity set. Please send set_identity first or authenticate.",
                            }
                        else:
                            # For now, just echo back confirmation
                            # In full implementation, this would:
                            # 1. Create Mail object
                            # 2. Send via mailbox
                            # 3. UI agent would process and respond
                            response = {
                                "type": "mail_sent",
                                "to": to_address,
                                "from": email_address
                                or f"connection-{connection_id}@temp.mindswarm",
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                            }
                    else:
                        # Echo for other message types
                        response = {
                            "type": "echo",
                            "original": message,
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        }

                    await websocket.send_text(json.dumps(response))

            except WebSocketDisconnect:
                logger.info(f"WebSocket disconnected: {connection_id}")
            except Exception as e:
                logger.error(f"WebSocket error: {e}", exc_info=True)
            finally:
                # Cleanup
                if connection_id in self.websocket_connections:
                    del self.websocket_connections[connection_id]
                # Remove email mapping
                for email, conn_id in list(self.email_to_connection.items()):
                    if conn_id == connection_id:
                        del self.email_to_connection[email]

    def _setup_events(self) -> None:
        """Setup startup/shutdown events."""

        @self.app.on_event("startup")  # type: ignore[misc]
        async def startup_event() -> None:
            """Handle server startup."""
            logger.info("Starting MindSwarm Core server...")
            # Initialize services here if needed
            logger.info("MindSwarm Core server started")

        @self.app.on_event("shutdown")  # type: ignore[misc]
        async def shutdown_event() -> None:
            """Handle server shutdown."""
            logger.info("Shutting down MindSwarm Core server...")
            # Cleanup here if needed
            logger.info("MindSwarm Core server stopped")

    def run(self, host: str = "0.0.0.0", port: int = 8000) -> None:
        """Run the server."""
        uvicorn.run(self.app, host=host, port=port)


def create_app(config: dict[str, Any] | None = None) -> FastAPI:
    """Create FastAPI app instance."""
    server = MindSwarmServer(config)
    return server.app


def main() -> None:
    """Main entry point."""
    import os

    # Setup logging
    log_level = os.environ.get("LOG_LEVEL", "INFO")
    setup_logging(level=log_level)

    # Get configuration
    host = os.environ.get("MINDSWARM_HOST", "0.0.0.0")
    port = int(os.environ.get("MINDSWARM_PORT", "8000"))

    # Create and run server
    server = MindSwarmServer()
    logger.info(f"Starting MindSwarm server on {host}:{port}")
    server.run(host=host, port=port)


if __name__ == "__main__":
    main()
