#!/usr/bin/env python3
"""
Mind-Swarm Server - Full Agent-First Implementation

This provides the complete server infrastructure for Mind-Swarm:
- WebSocket support for real-time RFC2822 mail communication
- Full agent lifecycle management
- UI agent spawning and mail routing
- Complete agent-first architecture
- Authentication and authorization
- Knowledge pack integration
"""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from mind_swarm.communication.mailbox import Mail, get_mailbox
from mind_swarm.core import get_logger, setup_logging
from mind_swarm.services.agents.agent_manager import AgentManager, get_agent_manager
from mind_swarm.services.agents.ui_agent import UIAgent
from mind_swarm.services.project_service import ProjectService
from mind_swarm.utils.constants import get_context_manager_email, get_root_agent_email

from .auth_middleware import WebSocketAuthMiddleware
from .auth_routes import router as auth_router

logger = get_logger(__name__)


class Mind_SwarmServer:
    """Core Mind-Swarm server infrastructure."""

    def __init__(self, config: dict[str, Any] | None = None):
        from mind_swarm.core.settings import get_settings

        # Get settings
        settings = get_settings()

        # Use provided config or create from settings
        if config is None:
            self.config = settings.get_config_dict()
        else:
            self.config = config

        # Ensure runtime paths are set
        if "runtime_paths" not in self.config:
            self.config["runtime_paths"] = settings.runtime_paths

        runtime_paths = self.config["runtime_paths"]
        logger.info(f"Using runtime paths: {[str(p) for p in runtime_paths]}")

        self.app = FastAPI(
            title="Mind-Swarm Core Server",
            version="0.1.0",
            description="Core WebSocket infrastructure for Mind-Swarm",
        )

        # WebSocket tracking
        self.websocket_connections: dict[str, WebSocket] = {}
        self.email_to_connection: dict[str, str] = {}  # email -> connection_id mapping

        # Initialize UI Agent service
        self.agent_manager = AgentManager(config=self.config)
        self.ui_agent_service = UIAgent(self.agent_manager)

        # Set the global agent manager instance for backward compatibility
        # This allows tools using get_agent_manager() to work
        from mind_swarm.services.agents.agent_manager import set_agent_manager

        set_agent_manager(self.agent_manager)

        # Initialize core services like in LEGACY
        from mind_swarm.utils.constants import DEFAULT_DATA_PATH

        data_dir = self.config.get("data_dir", DEFAULT_DATA_PATH)
        # Expand tilde to home directory
        data_dir = Path(data_dir).expanduser()

        # Initialize ProjectService
        from mind_swarm.services.project_service import ProjectService

        self.project_service = ProjectService(str(data_dir))

        # Initialize StorageService
        from mind_swarm.storage import EnhancedJSONStorage, StorageService

        storage_backend = EnhancedJSONStorage(data_dir / "storage")
        self.storage_service = StorageService(storage_backend, enable_cache=True)

        # Register services with ServiceRegistry like in LEGACY
        from mind_swarm.services.service_registry import get_service_registry
        from mind_swarm.services.training_data_service import (
            TrainingDataService,
            get_training_data_service,
        )

        registry = get_service_registry()
        registry.register(ProjectService, self.project_service)
        registry.register(AgentManager, self.agent_manager)
        registry.register(UIAgent, self.ui_agent_service)
        registry.register(StorageService, self.storage_service)

        # Initialize and register training data service
        training_service = get_training_data_service()
        registry.register(TrainingDataService, training_service)

        # Initialize and register knowledge pack service
        from mind_swarm.services.knowledge_pack_service import KnowledgePackService

        knowledge_service = KnowledgePackService()
        # The service automatically loads runtime packs from mind-swarm-runtime/knowledge
        # TODO: Fix singleton pattern issue - see https://github.com/ltngt-ai/mind-swarm-core/issues/64
        registry.register(KnowledgePackService, knowledge_service)

        logger.info("Registered core services with ServiceRegistry")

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
                    "service": "Mind-Swarm Core Server",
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
            user_id = f"user-{connection_id[:8]}"  # Default anonymous ID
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
                        f"Authenticated WebSocket connection for user: {session.username} (id: {user_id})"
                    )
                else:
                    # user_id already set as default
                    logger.info(
                        f"Anonymous WebSocket connection: {connection_id} - {auth_message}"
                    )
            except Exception as e:
                logger.error(
                    f"Error during WebSocket authentication: {e}", exc_info=True
                )
                # Fallback to anonymous - user_id handled later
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

                        # For authenticated users, ALWAYS use their system email
                        if authenticated and session:
                            # Get the user's system email from auth service
                            from mind_swarm.auth import AuthService

                            auth_service = AuthService()
                            user = auth_service.user_storage.get_user_by_id(
                                session.user_id
                            )

                            if user and user.system_email:
                                # ALWAYS use the system email, ignore what frontend sends
                                email_address = user.system_email
                                logger.info(
                                    f"Using system email {email_address} for user {session.username}"
                                )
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
                                    "auth_agent_email": "AUTH@00000000-0000-0000-0000-000000000000.local.mind_swarm.ai",
                                    "connection_id": connection_id,
                                    "authenticated": False,
                                }
                            else:
                                # For authenticated users, create UI Agent
                                if not session:
                                    logger.error(
                                        "Authenticated but no session - this shouldn't happen"
                                    )
                                    continue

                                try:
                                    ui_agent_email = await self.ui_agent_service.create_ui_agent_for_session(
                                        user_id=session.user_id,
                                        email_address=email_address,
                                    )

                                    if ui_agent_email:
                                        # Register WebSocket connection with UI agent service
                                        self.ui_agent_service.register_websocket(
                                            email_address, websocket
                                        )

                                        response = {
                                            "type": "identity_confirmed",
                                            "email_address": email_address,
                                            "connection_id": connection_id,
                                            "authenticated": True,
                                            "ui_agent_email": ui_agent_email,
                                        }
                                        logger.info(
                                            f"Created UI agent {ui_agent_email} for user {email_address}"
                                        )
                                    else:
                                        response = {
                                            "type": "error",
                                            "error": "Failed to create UI agent for authenticated user",
                                        }
                                        logger.error(
                                            f"Failed to create UI agent for user {email_address}"
                                        )
                                except Exception as e:
                                    logger.error(
                                        f"Error creating UI agent for user {email_address}: {e}",
                                        exc_info=True,
                                    )
                                    response = {
                                        "type": "error",
                                        "error": f"UI agent creation failed: {str(e)}",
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
                        auth_agent_address = "AUTH@00000000-0000-0000-0000-000000000000.local.mind_swarm.ai"

                        # Allow auth requests without identity
                        if not email_address and to_address != auth_agent_address:
                            response = {
                                "type": "error",
                                "error": "No identity set. Please send set_identity first or authenticate.",
                            }
                        else:
                            # Route mail through UI agent service
                            try:
                                # Create Mail object from the message
                                mail_data = message.get("mail", {})
                                mail = Mail(
                                    from_address=email_address
                                    or f"connection-{connection_id}@temp.mindswarm",
                                    to_address=to_address,
                                    subject=mail_data.get("subject", ""),
                                    body=mail_data.get("body", ""),
                                )

                                # Send through UI agent service
                                status = (
                                    await self.ui_agent_service.handle_frontend_mail(
                                        mail, websocket
                                    )
                                )

                                response = {
                                    "type": "mail_sent",
                                    "to": to_address,
                                    "from": mail.from_address,
                                    "timestamp": datetime.now(timezone.utc).isoformat(),
                                    "status": status,
                                }

                            except Exception as e:
                                logger.error(f"Error handling mail: {e}", exc_info=True)
                                response = {
                                    "type": "error",
                                    "error": f"Mail handling failed: {str(e)}",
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

                # Remove email mapping and unregister from UI agent service
                for email, conn_id in list(self.email_to_connection.items()):
                    if conn_id == connection_id:
                        del self.email_to_connection[email]
                        # Unregister from UI agent service
                        self.ui_agent_service.unregister_websocket(email)
                        logger.info(
                            f"Unregistered WebSocket {connection_id} for user {email}"
                        )

    def _setup_events(self) -> None:
        """Setup startup/shutdown events."""

        @self.app.on_event("startup")  # type: ignore[misc]
        async def startup_event() -> None:
            """Handle server startup."""
            logger.info("Starting Mind-Swarm Core server...")

            # Create the ROOT agent if it doesn't exist

            agent_manager = get_agent_manager()
            if agent_manager:
                try:
                    # The system project is created automatically by ProjectService
                    # at ~/.mind_swarm/data/system with ID "00000000-0000-0000-0000-000000000000"

                    # Check if ROOT agent exists
                    # TODO: Add agent_manager.agent_exists(email) to avoid loading all agents
                    root_email = get_root_agent_email()
                    all_agents = agent_manager.get_agent_states()

                    if root_email not in all_agents:
                        logger.info("Creating system ROOT agent...")
                        await agent_manager.create_agent(
                            project_id=ProjectService.SYSTEM_PROJECT_ID,
                            agent_type="root",
                            agent_id="root",
                            template_vars={
                                "name": "System ROOT Agent",
                                "project_id": ProjectService.SYSTEM_PROJECT_ID,
                                "project_name": "System",
                            },
                        )
                        logger.info("System ROOT agent created successfully")
                    else:
                        logger.info("System ROOT agent already exists")

                    # Check if context_manager agent exists
                    context_manager_email = get_context_manager_email()
                    if context_manager_email not in all_agents:
                        logger.info("Creating system context_manager agent...")
                        await agent_manager.create_agent(
                            project_id=ProjectService.SYSTEM_PROJECT_ID,
                            agent_type="context_manager",
                            agent_id="context_manager",
                            template_vars={
                                "name": "Context Manager Agent",
                                "project_id": ProjectService.SYSTEM_PROJECT_ID,
                                "project_name": "System",
                            },
                        )
                        logger.info("System context_manager agent created successfully")
                    else:
                        logger.info("System context_manager agent already exists")

                except Exception:
                    logger.exception("Failed to create system agents")
                    # Don't fail startup if system agents can't be created

            logger.info("Mind-Swarm Core server started")

        @self.app.on_event("shutdown")  # type: ignore[misc]
        async def shutdown_event() -> None:
            """Handle server shutdown."""
            logger.info("Shutting down Mind-Swarm Core server...")

            # Persist all agent states before shutdown
            from mind_swarm.agent.lifecycle import sync_agent_state

            agent_manager = get_agent_manager()
            if agent_manager:
                logger.info("Persisting all agent states before shutdown...")

                # Persist state for all running agents
                for project_id, project_sessions in agent_manager.sessions.items():
                    for agent_id, session in project_sessions.items():
                        try:
                            await sync_agent_state(session)
                            logger.debug(
                                f"Persisted state for agent {agent_id} in project {project_id}"
                            )
                        except Exception as e:
                            logger.error(f"Failed to persist agent {agent_id}: {e}")

                # Now stop the agent manager
                logger.info("Stopping agent manager...")
                await agent_manager.stop()

            logger.info("Mind-Swarm Core server stopped")

    def run(self, host: str = "0.0.0.0", port: int = 8000) -> None:
        """Run the server."""
        uvicorn.run(self.app, host=host, port=port)


def create_app(config: dict[str, Any] | None = None) -> FastAPI:
    """Create FastAPI app instance."""
    server = Mind_SwarmServer(config)
    return server.app


def main() -> None:
    """Main entry point."""
    from mind_swarm.core.settings import get_settings

    # Get settings
    settings = get_settings()

    # Setup logging
    setup_logging(level=settings.log_level)

    # Get configuration
    host = settings.host
    port = settings.port

    # Create and run server with settings config
    config = settings.get_config_dict()
    server = Mind_SwarmServer(config=config)
    logger.info(f"Starting Mind-Swarm server on {host}:{port}")
    server.run(host=host, port=port)


if __name__ == "__main__":
    main()
