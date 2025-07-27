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
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from mind_swarm.communication.mailbox import Mail, get_mailbox
from mind_swarm.core import get_logger
from mind_swarm.services.agents.agent_manager import AgentManager, get_agent_manager
from mind_swarm.utils.constants import get_root_agent_email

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

        # Initialize core services in proper order
        from mind_swarm.utils.constants import DEFAULT_DATA_PATH

        data_dir = self.config.get("data_dir", DEFAULT_DATA_PATH)
        # Expand tilde to home directory
        data_dir = Path(data_dir).expanduser()

        # Initialize StorageService FIRST (needed for persistent mailbox)
        from mind_swarm.storage import EnhancedJSONStorage, StorageService

        storage_backend = EnhancedJSONStorage(data_dir / "storage")
        self.storage_service = StorageService(storage_backend, enable_cache=True)

        # Initialize persistent mailbox BEFORE any service that uses mailbox
        from mind_swarm.communication.mailbox import MailboxSystem, set_mailbox
        from mind_swarm.communication.persistent_mailbox_registry import (
            PersistentMailboxRegistry,
        )

        # Create persistent registry
        persistent_registry = PersistentMailboxRegistry(self.storage_service)

        # Create mailbox system with persistent registry
        persistent_mailbox = MailboxSystem(registry=persistent_registry)

        # Set as global mailbox BEFORE any service initialization
        set_mailbox(persistent_mailbox)

        logger.info("Initialized persistent mailbox registry")

        # Store reference for loading during startup
        self.persistent_registry = persistent_registry

        # Initialize PathManager service with user storage access FIRST
        from mind_swarm.services.path_manager import initialize_path_manager
        from mind_swarm.storage.user_storage import UserStorage

        # Create user storage instance for PathManager
        user_storage = UserStorage()
        self.path_manager = initialize_path_manager(user_storage)

        # NOW initialize Agent Manager (will use persistent mailbox)
        self.agent_manager = AgentManager(config=self.config)

        # Set the global agent manager instance for backward compatibility
        # This allows tools using get_agent_manager() to work
        from mind_swarm.services.agents.agent_manager import set_agent_manager

        set_agent_manager(self.agent_manager)

        # Initialize SubspaceService early since it's needed for user agent creation
        from mind_swarm.services.subspace_service import SubspaceService

        # Use PathManager for consistent system subspaces path
        subspaces_path = self.path_manager.system_subspaces_dir
        self.subspace_service = SubspaceService(
            self.storage_service, subspaces_path, self.agent_manager
        )

        # Initialize MailingListService
        from mind_swarm.services.mailing_list_service import MailingListService

        self.mailing_list_service = MailingListService()

        # Register services with ServiceRegistry
        from mind_swarm.services.service_registry import get_service_registry

        registry = get_service_registry()
        registry.register(AgentManager, self.agent_manager)
        registry.register(StorageService, self.storage_service)
        # SECURITY: SubspaceService removed from registry to prevent agents getting system context
        # Agents must use PathManager for subspace operations
        registry.register(MailingListService, self.mailing_list_service)

        # Register PathManager service
        from mind_swarm.services.path_manager import PathManager

        registry.register(PathManager, self.path_manager)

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

                    # Debug log all incoming messages
                    logger.info(
                        f"WebSocket received message type: {message.get('type', 'unknown')}"
                    )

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
                                # For authenticated users, create/resume M-Brain user agent
                                if not session:
                                    logger.error(
                                        "Authenticated but no session - this shouldn't happen"
                                    )
                                    continue

                                try:
                                    # Create/resume persistent M-Brain user agent

                                    # Get the user object to determine their base directory
                                    from mind_swarm.auth import AuthService
                                    from mind_swarm.utils.user_agent import (
                                        get_or_create_user_agent,
                                    )

                                    # Initialize user-specific subspace service
                                    from mind_swarm.utils.user_directories import (
                                        ensure_user_workspace,
                                    )

                                    auth_service = AuthService()
                                    user = auth_service.user_storage.get_user_by_id(
                                        session.user_id
                                    )

                                    if not user:
                                        logger.error(
                                            f"Could not find user {session.user_id} for subspace setup"
                                        )
                                        response = {
                                            "type": "error",
                                            "error": "User not found for workspace setup",
                                        }
                                        continue

                                    # Ensure user workspace exists (creates base directory structure)
                                    ensure_user_workspace(user)

                                    # Create/resume user agent in server's system subspace
                                    # Pass global subspace service since user agents live in system subspace
                                    (
                                        agent_id,
                                        agent_email_address,
                                    ) = await get_or_create_user_agent(
                                        agent_manager=self.agent_manager,
                                        subspace_service=self.subspace_service,  # Global subspace service
                                        user_id=session.user_id,
                                        user_login=session.username,
                                        user=user,  # Pass user object for future reference
                                    )

                                    logger.info(
                                        f"User agent ready: {agent_email_address} for user {email_address}"
                                    )

                                    response = {
                                        "type": "identity_confirmed",
                                        "email_address": email_address,  # User's permanent email
                                        "user_agent_email": agent_email_address,  # Agent to send commands to
                                        "connection_id": connection_id,
                                        "authenticated": True,
                                    }
                                    logger.info(
                                        f"WebSocket connection established for user {email_address}, agent: {agent_email_address}"
                                    )

                                    # Register mail notification handler for the user's external email
                                    mailbox = get_mailbox()

                                    # Create mail notification handler with proper closure
                                    def make_mail_notification_handler(
                                        user_email: str,
                                    ) -> Any:
                                        """Create mail notification handler with proper closure."""

                                        async def mail_notification_handler(
                                            mail: Mail,
                                        ) -> None:
                                            """Send mail notification to WebSocket client."""
                                            try:
                                                logger.info(
                                                    f"MAIL NOTIFICATION: Sending notification for mail from {mail.from_address} to {mail.to_address}"
                                                )
                                                notification = {
                                                    "type": "mail_notification",
                                                    "message_id": mail.message_id,
                                                    "from": mail.from_address,
                                                    "to": mail.to_address,
                                                    "subject": mail.subject,
                                                    "body": mail.body,
                                                    "timestamp": mail.timestamp.isoformat(),
                                                    "in_reply_to": mail.in_reply_to,
                                                }
                                                await websocket.send_json(notification)
                                                logger.info(
                                                    f"MAIL NOTIFICATION: Successfully sent notification to user {user_email}"
                                                )
                                            except Exception as e:
                                                logger.error(
                                                    f"MAIL NOTIFICATION: Failed to send notification: {e}"
                                                )

                                        return mail_notification_handler

                                    # Register handler for mail sent TO the user's external email
                                    mailbox.register_notification_handler(
                                        email_address,
                                        make_mail_notification_handler(email_address),
                                    )
                                    logger.info(
                                        f"Registered mail notification handler for {email_address}"
                                    )
                                except Exception as e:
                                    logger.error(
                                        f"Error establishing WebSocket for user {email_address}: {e}",
                                        exc_info=True,
                                    )
                                    response = {
                                        "type": "error",
                                        "error": f"Connection failed: {str(e)}",
                                    }
                        else:
                            response = {
                                "type": "error",
                                "error": "email_address required for set_identity",
                            }

                    # Handle mail messages
                    elif message.get("type") == "mail" or "mail" in message:
                        logger.info(f"[DEBUG] Processing mail message: {message}")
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
                                    subject=headers.get("Subject", ""),
                                    body=mail_data.get("body", ""),
                                )

                                # TODO: Send through persistent M-Brain user agent
                                # For now, send directly to mailbox
                                mailbox = get_mailbox()
                                result = await mailbox.send_mail(mail)

                                response = {
                                    "type": "mail_sent",
                                    "to": to_address,
                                    "from": mail.from_address,
                                    "timestamp": datetime.now(timezone.utc).isoformat(),
                                    "status": "sent" if result else "failed",
                                }

                            except Exception as e:
                                logger.error(f"Error handling mail: {e}", exc_info=True)
                                response = {
                                    "type": "error",
                                    "error": f"Mail handling failed: {str(e)}",
                                }
                    else:
                        logger.info(f"[DEBUG] Unhandled WebSocket message: {message}")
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

                # Remove email mapping and cleanup user agent
                for email, conn_id in list(self.email_to_connection.items()):
                    if conn_id == connection_id:
                        del self.email_to_connection[email]

                        # Cleanup persistent M-Brain user agent if this was an authenticated user
                        if authenticated and session:
                            try:
                                from mind_swarm.utils.user_agent import (
                                    cleanup_user_agent,
                                    sanitize_user_to_agent_id,
                                )

                                # Calculate agent details same way as creation
                                user_id_short = session.user_id[:8]
                                login_sanitized = sanitize_user_to_agent_id(
                                    session.username
                                )
                                agent_id = f"user-{user_id_short}-{login_sanitized}"
                                subspace_name = (
                                    "system"  # User agents live in system subspace
                                )
                                from mind_swarm.communication.mailbox import (
                                    make_email_address,
                                )

                                agent_email_address = make_email_address(
                                    agent_id, subspace_name
                                )

                                # Put agent to sleep to conserve resources
                                await cleanup_user_agent(
                                    agent_manager=self.agent_manager,
                                    agent_id=agent_id,
                                    email_address=agent_email_address,
                                )

                                logger.info(
                                    f"Cleaned up user agent {agent_email_address} for disconnected user {email}"
                                )
                            except Exception as e:
                                logger.error(f"Error cleaning up user agent: {e}")

                        logger.info(
                            f"Unregistered WebSocket {connection_id} for user {email}"
                        )

    async def _discover_existing_agents(self) -> None:
        """Discover existing agents on disk and register them with lifecycle manager."""
        try:
            from mind_swarm.agent.mbrain.mbrain_lifecycle import get_lifecycle_manager
            from mind_swarm.services.path_manager import get_path_manager

            lifecycle_manager = get_lifecycle_manager()
            path_manager = get_path_manager()
            discovered_count = 0

            # Scan system subspaces
            system_subspaces_path = path_manager.get_system_subspaces_path()
            if system_subspaces_path.exists():
                for subspace_dir in system_subspaces_path.iterdir():
                    if subspace_dir.is_dir() and not subspace_dir.name.startswith("."):
                        discovered_count += await self._discover_agents_in_subspace(
                            subspace_dir, subspace_dir.name, lifecycle_manager
                        )

            # Scan user subspaces
            if path_manager.user_storage:
                users = path_manager.user_storage.list_users()
                for user in users:
                    user_subspaces_path = path_manager.get_user_subspaces_path(
                        user.user_id
                    )
                    if user_subspaces_path.exists():
                        for subspace_dir in user_subspaces_path.iterdir():
                            if (
                                subspace_dir.is_dir()
                                and not subspace_dir.name.startswith(".")
                            ):
                                discovered_count += (
                                    await self._discover_agents_in_subspace(
                                        subspace_dir,
                                        subspace_dir.name,
                                        lifecycle_manager,
                                    )
                                )

            logger.info(
                f"Agent discovery complete: registered {discovered_count} existing agents"
            )

        except Exception as e:
            logger.error(f"Failed to discover existing agents: {e}")

    async def _discover_agents_in_subspace(
        self, subspace_path: Path, subspace_name: str, lifecycle_manager: Any
    ) -> int:
        """Discover agents in a specific subspace directory."""
        from mind_swarm.communication.mailbox import make_email_address

        discovered_count = 0

        # Look for agent directories in subspace/home/
        home_path = subspace_path / "home"
        if not home_path.exists():
            return 0

        for agent_dir in home_path.iterdir():
            if not agent_dir.is_dir():
                continue

            # Check if agent has state.json (indicates it's an M-brain agent)
            state_file = agent_dir / "state.json"
            if not state_file.exists():
                continue

            agent_id = agent_dir.name
            agent_email = make_email_address(agent_id, subspace_name)

            # Check if already registered
            if lifecycle_manager.get_agent_context(agent_id):
                logger.debug(f"Agent {agent_id} already registered")
                continue

            # Register with lifecycle manager and AgentManager
            try:
                # First check if already registered in lifecycle manager
                if lifecycle_manager.get_agent_context(agent_id):
                    logger.debug(
                        f"Agent {agent_id} already registered in lifecycle manager"
                    )
                else:
                    await lifecycle_manager.create_agent(
                        agent_id=agent_id,
                        subspace_name=subspace_name,
                        agent_email=agent_email,
                        agent_home_path=str(agent_dir),
                        priority=1,
                    )
                    logger.debug(f"Registered {agent_email} with lifecycle manager")

                # Now register with AgentManager if not already present
                from datetime import datetime, timezone

                from mind_swarm.agent.session import AgentSession, AgentState
                from mind_swarm.communication.mailbox import get_mailbox
                from mind_swarm.services.agents.agent_manager import get_agent_manager

                agent_manager = get_agent_manager()
                if agent_manager:
                    # Check if agent session already exists
                    if subspace_name not in agent_manager.sessions:
                        agent_manager.sessions[subspace_name] = {}

                    if agent_id not in agent_manager.sessions[subspace_name]:
                        # Create a minimal session for registry tracking
                        metadata = {
                            "email": agent_email,
                            "agent_type": "mayor",  # Default - will be updated if we can determine actual type
                            "is_mbrain": True,
                            "instance_id": agent_id,
                            "loaded_on_startup": True,
                        }

                        # Try to determine agent type from state file
                        if state_file.exists():
                            try:
                                import json

                                with open(state_file) as f:
                                    state_data = json.load(f)
                                if "shared_rom" in state_data and isinstance(
                                    state_data["shared_rom"], dict
                                ):
                                    actual_type = state_data["shared_rom"].get(
                                        "mbrain_type"
                                    )
                                    if actual_type:
                                        metadata["agent_type"] = actual_type
                            except Exception as e:
                                logger.debug(
                                    f"Could not read agent type from {state_file}: {e}"
                                )

                        # Create session without executor (will be created on wake)
                        session = AgentSession(
                            agent_id=agent_id,
                            project_id=subspace_name,
                            agent=None,  # No executor until wake
                            state=AgentState.IDLE,
                            metadata=metadata,
                        )

                        agent_manager.sessions[subspace_name][agent_id] = session
                        logger.debug(f"Created AgentManager session for {agent_email}")

                        # Register mailbox if not already registered
                        mailbox = get_mailbox()
                        try:
                            mailbox.register_mailbox(
                                email_address=agent_email,
                                agent_id=agent_id,
                                project_id=subspace_name,
                                metadata={
                                    "agent_type": metadata["agent_type"],
                                    "is_mbrain": True,
                                    "loaded_on_startup": True,
                                    "created_at": datetime.now(timezone.utc),
                                },
                            )
                            logger.debug(f"Registered mailbox for {agent_email}")
                        except Exception as e:
                            # Mailbox might already be registered
                            logger.debug(f"Mailbox registration for {agent_email}: {e}")

                discovered_count += 1
                logger.info(f"Discovered and registered existing agent: {agent_email}")

            except Exception as e:
                logger.warning(f"Failed to register existing agent {agent_email}: {e}")

        return discovered_count

    def _setup_events(self) -> None:
        """Setup startup/shutdown events."""

        @self.app.on_event("startup")  # type: ignore[misc]
        async def startup_event() -> None:
            """Handle server startup."""
            logger.info("Starting Mind-Swarm Core server...")

            # Load existing mailbox registrations from storage
            # The persistent mailbox was already initialized in __init__
            await self.persistent_registry.load_from_storage()
            logger.info("Loaded existing mailbox registrations")

            # Create the ROOT agent if it doesn't exist

            # Create system subspace if it doesn't exist
            try:
                from mind_swarm.schemas.subspace import SubspaceCreate

                try:
                    # Check if system subspace exists
                    await self.subspace_service.get_subspace("system")
                    logger.info("System subspace already exists")
                except Exception:
                    # Create system subspace
                    logger.info("Creating system subspace...")
                    system_subspace = SubspaceCreate(
                        name="system",
                        owner_id="system",
                        display_name="System",
                        description="System subspace for system agents",
                        mayor_config=None,
                    )
                    await self.subspace_service.create_subspace(system_subspace)
                    logger.info("System subspace created successfully")

            except Exception as e:
                logger.warning(f"Failed to initialize system subspace: {e}")
                # Don't fail startup if subspace creation fails

            agent_manager = get_agent_manager()
            if agent_manager:
                # Start the agent manager to initialize wake handlers
                await agent_manager.start()
                logger.info("Agent manager started with wake handlers initialized")

                # Discover and register existing agents with lifecycle manager
                await self._discover_existing_agents()
                logger.info("Discovered and registered existing agents")

                try:
                    # Check if ROOT agent exists
                    # TODO: Add agent_manager.agent_exists(email) to avoid loading all agents
                    root_email = get_root_agent_email()
                    all_agents = agent_manager.get_agent_states()

                    if root_email not in all_agents:
                        logger.info("Creating system ROOT agent...")
                        # Use the new create_mbrain_in_subspace method for system agents
                        # Use "root" type which is appropriate for system administration
                        await agent_manager.create_mbrain_in_subspace(
                            subspace_name="system",
                            agent_id="root",
                            mbrain_type="root",
                            template_vars={
                                "name": "System ROOT Agent",
                                "subspace_name": "system",
                                "role": "System administrator and root agent",
                            },
                        )
                        logger.info("System ROOT agent created successfully")
                    else:
                        logger.info("System ROOT agent already exists")

                    # Create OPTIMIZER agent
                    optimizer_email = "optimizer@system.local.mind-swarm.ai"
                    if optimizer_email not in all_agents:
                        logger.info("Creating system OPTIMIZER agent...")
                        await agent_manager.create_mbrain_in_subspace(
                            subspace_name="system",
                            agent_id="optimizer",
                            mbrain_type="optimizer",
                            template_vars={
                                "name": "System Optimizer Agent",
                                "subspace_name": "system",
                                "role": "DSPy optimization and behavioral testing agent",
                            },
                        )
                        logger.info("System OPTIMIZER agent created successfully")
                    else:
                        logger.info("System OPTIMIZER agent already exists")

                except Exception:
                    logger.exception("Failed to create system agents")
                    # Don't fail startup if system agents can't be created

            logger.info("Mind-Swarm Core server started")
            logger.info(f"LOGGING TEST: Current logger level is {logger.level}")
            logger.info(
                f"LOGGING TEST: Root logger level is {logging.getLogger().level}"
            )
            logger.debug(
                "DEBUG TEST: This should only appear when debug logging is enabled"
            )

        @self.app.on_event("shutdown")  # type: ignore[misc]
        async def shutdown_event() -> None:
            """Handle server shutdown."""
            logger.info("Shutting down Mind-Swarm Core server...")

            # Stop agent manager
            agent_manager = get_agent_manager()
            if agent_manager:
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

    # NOTE: Logging is already set up in run_server.py - don't override it here!
    # The run_server.py script handles LOG_LEVEL environment variable properly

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
