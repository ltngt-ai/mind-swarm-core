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

import argparse
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from mindswarm.core import get_logger, setup_logging
from mindswarm.core.communication.mail_result import MailSuccess
from mindswarm.core.communication.mailbox import Mail, MessagePriority, get_mailbox
from mindswarm.services.agents.agent_manager import AgentManager
from mindswarm.services.agents.ui_agent import UIAgent
from mindswarm.services.event_service_simple import EventService
from mindswarm.services.project_service import ProjectService
from mindswarm.services.service_registry import get_service_registry

from .auth_middleware import WebSocketAuthMiddleware
from .auth_routes import router as auth_router

logger = get_logger(__name__)


class MindSwarmServer:
    """Full agent-first MindSwarm server."""

    def __init__(self, config: Optional[dict[str, Any]] = None):
        self.config = config or {}

        # Set up runtime path - default to ../mindswarm-runtime
        runtime_path = os.environ.get("MINDSWARM_RUNTIME_PATH", "../mindswarm-runtime")
        runtime_path = Path(runtime_path).resolve()

        # Add runtime paths to config for AgentManager
        self.config["runtime_paths"] = [runtime_path]

        logger.info(f"Using runtime path: {runtime_path}")

        self.app = FastAPI(
            title="MindSwarm Server",
            version="0.1.0",
            description="Full agent-first infrastructure for MindSwarm",
        )

        # Core services
        self.registry = get_service_registry()
        self.agent_manager = AgentManager(config=self.config)
        self.ui_agent = UIAgent(self.agent_manager)
        self.event_service = EventService()
        self.project_service = ProjectService()

        # Register services
        self.registry.register(AgentManager, self.agent_manager)
        self.registry.register(UIAgent, self.ui_agent)
        self.registry.register(EventService, self.event_service)
        self.registry.register(ProjectService, self.project_service)

        # WebSocket tracking
        self.websocket_connections: dict[str, WebSocket] = {}
        self.email_to_connection: dict[str, str] = {}  # email -> connection_id mapping

        # Setup
        self._setup_cors()
        self._setup_routes()
        self._setup_events()

    def _setup_cors(self):
        """Configure CORS middleware."""
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=self.config.get("cors_origins", ["*"]),
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    def _setup_routes(self):
        """Setup HTTP and WebSocket routes."""

        # Add auth routes
        self.app.include_router(auth_router)

        @self.app.get("/health")
        async def health_check():
            """Health check endpoint."""
            # Get basic agent stats
            agent_stats = {
                "total_agents": len(
                    [
                        s
                        for sessions in self.agent_manager.sessions.values()
                        for s in sessions.values()
                    ]
                ),
                "active_agents": len(
                    [
                        s
                        for sessions in self.agent_manager.sessions.values()
                        for s in sessions.values()
                        if s.state == "active"
                    ]
                ),
                "idle_agents": len(
                    [
                        s
                        for sessions in self.agent_manager.sessions.values()
                        for s in sessions.values()
                        if s.state == "idle"
                    ]
                ),
            }
            return JSONResponse(
                content={
                    "status": "healthy",
                    "service": "mindswarm-server",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "connections": len(self.websocket_connections),
                    "agents": {
                        "total": agent_stats.get("total_agents", 0),
                        "active": agent_stats.get("active_agents", 0),
                        "idle": agent_stats.get("idle_agents", 0),
                    },
                }
            )

        @self.app.get("/")
        async def root():
            """Root endpoint."""
            return JSONResponse(
                content={
                    "service": "MindSwarm Server",
                    "version": "0.1.0",
                    "architecture": "agent-first",
                    "endpoints": {
                        "websocket": "/ws",
                        "health": "/health",
                        "auth": "/api/auth",
                    },
                }
            )

        @self.app.websocket("/ws")
        async def websocket_endpoint(websocket: WebSocket):
            """WebSocket endpoint for mail communication with full agent support."""
            await websocket.accept()
            connection_id = str(uuid.uuid4())
            authenticated = False
            session = None
            ui_agent_created = False

            try:
                # Check for authenticated session
                auth_middleware = WebSocketAuthMiddleware()
                (
                    authenticated,
                    session,
                    message,
                ) = await auth_middleware.authenticate_websocket(websocket)

                # Log authentication result
                logger.debug(
                    f"Auth result: authenticated={authenticated}, message={message}"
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
                        f"Anonymous WebSocket connection: {connection_id} - {message}"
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
                    message = json.loads(data)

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

                            # Register with UI agent service
                            self.ui_agent.register_websocket(email_address, websocket)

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
                                ui_agent_created = False
                            else:
                                # For authenticated users, create UI Agent
                                ui_agent_email = (
                                    await self.ui_agent.create_ui_agent_for_session(
                                        user_id, email_address
                                    )
                                )
                                if ui_agent_email:
                                    logger.info(
                                        f"Created UI Agent for authenticated session with email: {email_address}"
                                    )
                                    ui_agent_created = True
                                else:
                                    logger.warning(
                                        f"Failed to create UI Agent for session: {user_id}"
                                    )
                                    ui_agent_created = False

                                response = {
                                    "type": "identity_confirmed",
                                    "email_address": email_address,
                                    "ui_agent_email": ui_agent_email,
                                    "connection_id": connection_id,
                                    "authenticated": True,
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
                            # Extract mail from request
                            mail_dict = message.get("mail", {})
                            headers = mail_dict.get("headers", {})

                            # For authenticated users, always use their registered email as from_address
                            if email_address:
                                from_address = email_address
                            else:
                                # No identity yet - use temporary connection-based address for auth
                                from_address = (
                                    f"connection-{connection_id}@temp.mindswarm"
                                )

                            # Extract metadata
                            metadata = mail_dict.get("metadata", {}).copy()

                            # Move UI shortcut headers to metadata for processing
                            if "X-UI-Shortcut" in headers:
                                metadata["X-UI-Shortcut"] = headers["X-UI-Shortcut"]

                            # Include other metadata headers that start with X-
                            for header_name, header_value in headers.items():
                                if header_name.startswith("X-") and header_name not in [
                                    "X-Priority"
                                ]:
                                    if (
                                        header_name not in metadata
                                    ):  # Don't override explicit metadata
                                        metadata[header_name] = header_value

                            # Create Mail object
                            mail = Mail(
                                from_address=from_address,
                                to_address=headers.get(
                                    "To", "ui-agent@ui_agents.local.mindswarm.ltngt.ai"
                                ),
                                subject=headers.get("Subject", ""),
                                body=mail_dict.get("body", ""),
                                priority=MessagePriority[
                                    headers.get("X-Priority", "normal").upper()
                                ],
                                metadata=metadata,
                                message_id=headers.get("Message-ID"),
                            )

                            # Check authentication restrictions
                            if not authenticated:
                                # Only allow mail to AUTH agent
                                if mail.to_address != auth_agent_address:
                                    response = {
                                        "type": "error",
                                        "error": f"Authentication required. Please login first by sending mail to {auth_agent_address}",
                                    }
                                else:
                                    # Send to AUTH agent via mailbox
                                    mailbox = get_mailbox()
                                    result = mailbox.send_mail(mail)

                                    if isinstance(result, MailSuccess):
                                        response = {
                                            "type": "mail_sent",
                                            "message_id": result.message_id,
                                            "timestamp": result.timestamp.isoformat(),
                                        }
                                    else:
                                        response = {
                                            "type": "error",
                                            "error": result.message
                                            if hasattr(result, "message")
                                            else "Failed to send mail",
                                        }
                            else:
                                # Authenticated users can send mail anywhere
                                # Process through UI agent if it exists
                                if ui_agent_created:
                                    await self.ui_agent.handle_frontend_mail(mail)
                                    response = {
                                        "type": "mail_sent",
                                        "message_id": mail.message_id,
                                        "timestamp": mail.timestamp.isoformat(),
                                    }
                                else:
                                    # Direct mailbox send as fallback
                                    mailbox = get_mailbox()
                                    result = mailbox.send_mail(mail)

                                    if isinstance(result, MailSuccess):
                                        response = {
                                            "type": "mail_sent",
                                            "message_id": result.message_id,
                                            "timestamp": result.timestamp.isoformat(),
                                        }
                                    else:
                                        response = {
                                            "type": "error",
                                            "error": result.message
                                            if hasattr(result, "message")
                                            else "Failed to send mail",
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
                # Remove email mapping and unregister from UI agent
                for email, conn_id in list(self.email_to_connection.items()):
                    if conn_id == connection_id:
                        del self.email_to_connection[email]
                        self.ui_agent.unregister_websocket(email)

    def _setup_events(self):
        """Setup startup/shutdown events."""

        @self.app.on_event("startup")
        async def startup_event():
            """Handle server startup."""
            logger.info("Starting MindSwarm server...")

            # Initialize services
            try:
                # Register all user mailboxes
                from mindswarm.auth import AuthService

                auth_service = AuthService()
                auth_service.register_all_user_mailboxes()
            except Exception as e:
                logger.warning(f"Could not register user mailboxes: {e}")

            # Initialize runtime watcher with server's runtime paths
            try:
                from mindswarm.services.agents.runtime_watcher import (
                    ComponentChange,
                    ComponentType,
                    get_runtime_watcher,
                )

                runtime_watcher = get_runtime_watcher(
                    self.config.get("runtime_paths", [])
                )

                # Register listeners for component changes
                def handle_tool_change(change: ComponentChange):
                    logger.info(f"Tool changed: {change.component_id}")
                    try:
                        # Reload the tool in the runtime loader
                        from mindswarm.runtime.loader import RuntimeLoader

                        runtime_loader = RuntimeLoader(
                            self.config.get("runtime_paths", [])
                        )
                        loaded_tools = runtime_loader.load_tools()

                        # Find and re-register the changed tool
                        if change.component_id in loaded_tools:
                            tool_component = loaded_tools[change.component_id]
                            # The agent manager's _create_tool_instance will handle registration
                            logger.info(
                                f"Tool {change.component_id} will be reloaded on next use"
                            )
                    except Exception as e:
                        logger.error(f"Failed to handle tool change: {e}")

                def handle_agent_change(change: ComponentChange):
                    logger.info(f"Agent type changed: {change.component_id}")
                    try:
                        # For cascade changes from templates, extract the actual agent type
                        if change.component_id.startswith("cascade_from_"):
                            # This is a cascade from template change
                            template_id = change.component_id.replace(
                                "cascade_from_", ""
                            )
                            logger.info(
                                f"Template {template_id} changed, updating all agent instances"
                            )

                            # All agents need their prompts rebuilt when templates change
                            # since we don't track which agents use which templates
                            affected_sessions = []
                            for (
                                project_id,
                                project_agents,
                            ) in self.agent_manager.sessions.items():
                                for agent_id, session in project_agents.items():
                                    affected_sessions.append(
                                        (project_id, agent_id, session)
                                    )

                            # Trigger prompt rebuilding for all agents
                            for project_id, agent_id, session in affected_sessions:
                                try:
                                    session.agent.rebuild_system_prompt()
                                    logger.info(
                                        f"Triggered prompt rebuild for agent {agent_id} due to template change"
                                    )
                                except Exception as e:
                                    logger.error(
                                        f"Failed to update agent {agent_id}: {e}"
                                    )

                            logger.info(
                                f"Template {template_id} changed, {len(affected_sessions)} agents updated"
                            )
                        else:
                            # Direct agent type change
                            # Reload the agent type definition
                            from mindswarm.runtime.loader import RuntimeLoader

                            runtime_loader = RuntimeLoader(
                                self.config.get("runtime_paths", [])
                            )
                            loaded_agents = runtime_loader.load_agents()

                            if change.component_id in loaded_agents:
                                # Update agent registry if needed
                                agent_data = loaded_agents[change.component_id].data

                                # Find all active agent sessions of this type
                                affected_sessions = []
                                for (
                                    project_id,
                                    project_agents,
                                ) in self.agent_manager.sessions.items():
                                    for agent_id, session in project_agents.items():
                                        if session.agent_type == change.component_id:
                                            affected_sessions.append(
                                                (project_id, agent_id, session)
                                            )

                                # Trigger prompt rebuilding for affected agents
                                for project_id, agent_id, session in affected_sessions:
                                    try:
                                        # Call rebuild_system_prompt on the agent
                                        session.agent.rebuild_system_prompt()
                                        logger.info(
                                            f"Triggered prompt rebuild for agent {agent_id} of type {change.component_id}"
                                        )
                                    except Exception as e:
                                        logger.error(
                                            f"Failed to update agent {agent_id}: {e}"
                                        )

                                logger.info(
                                    f"Agent type {change.component_id} reloaded, {len(affected_sessions)} instances affected"
                                )
                    except Exception as e:
                        logger.error(f"Failed to handle agent change: {e}")

                runtime_watcher.register_listener(
                    ComponentType.TOOL, handle_tool_change
                )
                runtime_watcher.register_listener(
                    ComponentType.AGENT, handle_agent_change
                )

                # Also register for template changes since they affect agents
                def handle_template_change(change: ComponentChange):
                    logger.info(f"Template changed: {change.component_id}")
                    # Templates changes cascade to agents automatically via dependencies
                    # But we could add additional handling here if needed

                runtime_watcher.register_listener(
                    ComponentType.TEMPLATE, handle_template_change
                )

                logger.info("Runtime hot reload enabled")
            except Exception as e:
                logger.warning(f"Could not enable runtime hot reload: {e}")

            logger.info("MindSwarm server started")

        @self.app.on_event("shutdown")
        async def shutdown_event():
            """Handle server shutdown."""
            logger.info("Shutting down MindSwarm server...")

            # Stop runtime watcher
            try:
                from mindswarm.services.agents.runtime_watcher import (
                    stop_runtime_watcher,
                )

                stop_runtime_watcher()
                logger.info("Runtime watcher stopped")
            except Exception as e:
                logger.warning(f"Error stopping runtime watcher: {e}")

            # Shutdown UI Agent to save sessions
            await self.ui_agent.shutdown()

            # Stop agent manager
            await self.agent_manager.stop_all_agents()

            logger.info("MindSwarm server stopped")

    def run(self, host: str = "0.0.0.0", port: int = 8000):
        """Run the server."""
        uvicorn.run(self.app, host=host, port=port)


def create_app(config: Optional[dict[str, Any]] = None) -> FastAPI:
    """Create FastAPI app instance."""
    server = MindSwarmServer(config)
    return server.app


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="MindSwarm Server")
    parser.add_argument(
        "--host", default="0.0.0.0", help="Host to bind to (default: 0.0.0.0)"
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="Port to bind to (default: 8000)"
    )
    parser.add_argument("--log-level", default="INFO", help="Log level (default: INFO)")

    args = parser.parse_args()

    # Setup logging only if not already configured (run_server.py sets it up early)
    log_level = os.environ.get("LOG_LEVEL", args.log_level)
    if not logging.getLogger().handlers:
        setup_logging(level=log_level)

    # Override with environment variables if set
    host = os.environ.get("MINDSWARM_HOST", args.host)
    port = int(os.environ.get("MINDSWARM_PORT", args.port))

    # Create and run server
    server = MindSwarmServer()
    logger.info(f"Starting MindSwarm server on {host}:{port}")
    server.run(host=host, port=port)


if __name__ == "__main__":
    main()
