"""
UI Agent - WebSocket to Mailbox Bridge

A minimal service that:
1. Registers WebSocket connections for users
2. Forwards mail between WebSocket and mailbox
3. Creates UI Agent AI instances for users

That's it. No interception, no fast paths, no special handling.
Everything is handled by the UI Agent AI.
"""

import asyncio
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypedDict

from fastapi import WebSocket

from mind_swarm.context.unified_provider import UnifiedContextProvider
from mind_swarm.core.communication.mail_result import MailError
from mind_swarm.core.communication.mail_utils import extract_message_id
from mind_swarm.core.communication.mailbox import (
    Mail,
    MessagePriority,
    get_mailbox,
    make_email_address,
)
from mind_swarm.core.logging import get_logger
from mind_swarm.services.agents.agent_manager import AgentManager, AgentSession
from mind_swarm.services.service_registry import get_service_registry
from mind_swarm.services.ui_shortcuts import UIShortcutService


class ConversationContext(TypedDict):
    """Type definition for conversation context tracking."""

    frontend_message_id: str
    target_agent: str
    subject: str
    timestamp: str
    forwarded_to: str


logger = get_logger(__name__)


class UIAgent:
    """
    Minimal UI Agent - just a WebSocket to mailbox bridge.
    """

    # Constants for UI agents project
    UI_AGENTS_PROJECT_ID = "ui_agents"
    # Use temp directory with unique name for ephemeral UI agents
    UI_AGENTS_PROJECT_PATH = (
        Path(tempfile.gettempdir()) / f"mindswarm_ui_agents_{os.getpid()}"
    )

    def __init__(self, agent_manager: AgentManager):
        self.agent_manager = agent_manager
        self.mailbox = get_mailbox()
        self.ui_agent_project_id = self.UI_AGENTS_PROJECT_ID

        # WebSocket connections by user email
        self._websocket_connections: dict[str, WebSocket] = {}

        # UI Agent AI instances by user email
        self._user_ui_agents: dict[str, AgentSession] = {}

        # Track which emails we're handling
        self._handled_emails: set = set()

        # Conversation context tracking for correlation
        # Maps user_email -> {frontend_message_id -> conversation_context}
        self._conversation_contexts: dict[str, dict[str, ConversationContext]] = {}

        # UI shortcuts service for fast-path operations
        self._shortcuts_service = UIShortcutService()

        # Ensure UI agents project exists
        self._ensure_ui_agents_project()

    def _ensure_ui_agents_project(self) -> None:
        """Ensure the UI agents project exists."""
        try:
            # Create project directory
            self.UI_AGENTS_PROJECT_PATH.mkdir(parents=True, exist_ok=True)

            # Create .mindswarm/project.json if it doesn't exist
            project_json_path = (
                self.UI_AGENTS_PROJECT_PATH / ".mindswarm" / "project.json"
            )
            project_json_path.parent.mkdir(parents=True, exist_ok=True)

            if not project_json_path.exists():
                project_data = {
                    "id": self.UI_AGENTS_PROJECT_ID,
                    "name": "UI Agents Project",
                    "description": "MindSwarm UI agents for WebSocket connections",
                    "path": str(self.UI_AGENTS_PROJECT_PATH),
                    "mindswarm_path": str(project_json_path.parent),
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "settings": {
                        "persist_agents": False,  # UI agents are ephemeral, no persistence needed
                        "auto_resume": False,  # Don't resurrect UI agents on server restart
                    },
                }

                with open(project_json_path, "w") as f:
                    json.dump(project_data, f, indent=2)

                logger.info(
                    f"Created UI agents project at {self.UI_AGENTS_PROJECT_PATH}"
                )

            # Register with project service
            try:
                from mind_swarm.services.project_service import ProjectService
                from mind_swarm.services.service_registry import get_service_registry

                project_service = get_service_registry().get(ProjectService)
                if project_service:
                    # Import the project
                    imported = project_service.import_project(
                        str(self.UI_AGENTS_PROJECT_PATH)
                    )
                    if imported:
                        logger.info("Registered UI agents project with project service")
                    else:
                        logger.warning("Failed to import UI agents project")
            except Exception as e:
                logger.warning(
                    f"Could not register UI agents project with service: {e}"
                )
        except Exception as e:
            logger.error(f"Failed to ensure UI agents project exists: {e}")

    def register_websocket(self, user_email: str, websocket: WebSocket) -> None:
        """Register a WebSocket connection for a user."""
        self._websocket_connections[user_email] = websocket
        self._handled_emails.add(user_email)

        # Register with mailbox to get notified when mail arrives
        def mail_handler(mail: Mail) -> None:
            # Create async task to handle the mail
            asyncio.create_task(self.handle_mail_notification(mail))

        # Register handler for the user's email address
        # This will catch all mail sent TO the user from any agent
        self.mailbox.register_notification_handler(user_email, mail_handler)

        # Subscribe user to project events
        asyncio.create_task(self._subscribe_to_events(user_email))

        logger.info(f"Registered WebSocket and mail handler for user: {user_email}")

    def unregister_websocket(self, user_email: str) -> None:
        """Unregister a WebSocket connection."""
        if user_email in self._websocket_connections:
            del self._websocket_connections[user_email]
            self._handled_emails.discard(user_email)
            # Note: Mailbox doesn't have unregister, but handler will just do nothing if no connection

            # Unsubscribe from events
            asyncio.create_task(self._unsubscribe_from_events(user_email))

            logger.info(f"Unregistered WebSocket for user: {user_email}")

            # Clean up conversation contexts
            if user_email in self._conversation_contexts:
                del self._conversation_contexts[user_email]
                logger.info(f"Cleaned up conversation contexts for user: {user_email}")

            # Clean up UI agent context on disconnect
            asyncio.create_task(self._cleanup_user_context(user_email))

    async def _cleanup_user_context(self, user_email: str) -> None:
        """Clean up context for a specific user's UI agent."""
        try:
            if user_email in self._user_ui_agents:
                ui_agent = self._user_ui_agents[user_email]

                # Get context provider from registry
                registry = get_service_registry()
                # Get context provider instance from registry
                # Use get_service which returns an instance, not get which returns a class
                context_provider = getattr(registry, "get_service", registry.get)(UnifiedContextProvider)  # type: ignore[type-abstract]

                if context_provider:
                    # Reset the UI agent's context
                    context = context_provider.get_context(ui_agent.agent_id)
                    if context:
                        # UI agents should forget conversations on disconnect
                        context.reset_conversation(preserve_system=True)
                        logger.info(
                            f"Reset context for UI agent {ui_agent.agent_id} on disconnect"
                        )
        except Exception as e:
            logger.error(f"Error cleaning up UI agent context: {e}")

    async def _subscribe_to_events(self, user_email: str) -> None:
        """Subscribe user to relevant events."""
        try:
            from mind_swarm.services.event_notification_service import (
                EventNotificationService,
            )
            from mind_swarm.services.service_registry import get_service_registry

            event_service = get_service_registry().get(EventNotificationService)
            if event_service:
                # Subscribe to project events
                event_service.subscribe(
                    user_email, "project.created@events.local.mindswarm.ltngt.ai"
                )
                event_service.subscribe(
                    user_email, "project.updated@events.local.mindswarm.ltngt.ai"
                )
                event_service.subscribe(
                    user_email, "project.deleted@events.local.mindswarm.ltngt.ai"
                )

                logger.info(f"Subscribed {user_email} to project events")
        except Exception as e:
            logger.warning(f"Failed to subscribe {user_email} to events: {e}")

    async def _unsubscribe_from_events(self, user_email: str) -> None:
        """Unsubscribe user from all events."""
        try:
            from mind_swarm.services.event_notification_service import (
                EventNotificationService,
            )
            from mind_swarm.services.service_registry import get_service_registry

            event_service = get_service_registry().get(EventNotificationService)
            if event_service:
                removed = event_service.unsubscribe(user_email)
                if removed > 0:
                    logger.info(f"Unsubscribed {user_email} from {removed} events")
        except Exception as e:
            logger.warning(f"Failed to unsubscribe {user_email} from events: {e}")

    async def handle_frontend_mail(
        self, mail: Mail, websocket: WebSocket | None = None
    ) -> dict[str, Any]:
        """
        Handle mail from frontend - route it based on the to_address field.

        Args:
            mail: The mail message from frontend
            websocket: Optional WebSocket connection for this request

        Returns:
            Status dict (for logging purposes)
        """
        user_email = mail.from_address

        # Register WebSocket if provided
        if websocket:
            self.register_websocket(user_email, websocket)

        try:
            # Check if mail has a specific to_address (not the default UI agent)
            target_email = mail.to_address

            # If the to_address is the generic UI agent address, we need to route to the user's specific UI agent
            if target_email == "ui-agent@ui_agents.local.mindswarm.ltngt.ai":
                # Get or create UI Agent AI for this user
                ui_agent_email = await self._get_or_create_ui_agent(user_email)
                if not ui_agent_email:
                    # Send error mail back
                    error_mail = Mail(
                        from_address=make_email_address("ui-agent", "ui_agents"),
                        to_address=mail.from_address,
                        subject=f"Re: {mail.subject}",
                        body="Failed to create UI Agent for your session. Please try again.",
                        priority=MessagePriority.HIGH,
                        in_reply_to=mail.message_id,
                    )
                    result = self.mailbox.send_mail(error_mail)
                    if isinstance(result, MailError):
                        logger.warning(f"Failed to send error mail: {result.message}")
                    return {"status": "error", "error": "Failed to create UI Agent"}

                # Update target to the user's specific UI agent
                target_email = ui_agent_email

            # Forward mail to the specified target (UI agent or specialist agent)
            # Generate new message ID for the forwarded mail to maintain proper threading

            # Store conversation context for correlation tracking
            context: ConversationContext = {
                "frontend_message_id": mail.message_id,
                "target_agent": target_email,
                "subject": mail.subject,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "forwarded_to": target_email,
            }
            self._store_conversation_context(user_email, mail.message_id, context)

            # Store original frontend Message-ID in metadata for correlation tracking
            # IMPORTANT: Preserve all existing metadata (like X-UI-Shortcut) and only add tracking metadata
            logger.debug(
                f"[UI_AGENT] Original mail metadata before forwarding: {mail.metadata}"
            )
            forwarded_metadata = (mail.metadata or {}).copy()
            forwarded_metadata["original_frontend_message_id"] = mail.message_id
            forwarded_metadata[
                "conversation_user"
            ] = user_email  # Track which user this is for
            logger.debug(
                f"[UI_AGENT] Forwarded mail metadata after adding tracking: {forwarded_metadata}"
            )

            forwarded_mail = Mail(
                from_address=mail.from_address,
                to_address=target_email,
                subject=mail.subject,
                body=mail.body,
                priority=mail.priority,
                metadata=forwarded_metadata,
                # Don't preserve message_id - let it generate a new one
                # The original message_id will be preserved in threading headers
                in_reply_to=mail.message_id,  # Thread to original message
                references=[mail.message_id],  # Include original in thread history
            )

            result = self.mailbox.send_mail(forwarded_mail)

            if isinstance(result, MailError):
                logger.error(f"Failed to forward mail: {result.message}")
                return {
                    "status": "error",
                    "error": f"Failed to forward mail: {result.message}",
                }

            mail_id = extract_message_id(result) or "unknown"
            logger.info(f"Forwarded mail from {user_email} to: {target_email}")

            return {
                "status": "mail_forwarded",
                "target": target_email,
                "mail_id": mail_id,
            }

        except Exception as e:
            logger.error(f"Error handling frontend mail: {e}")
            return {"status": "error", "error": str(e)}

    async def _get_or_create_ui_agent(self, user_email: str) -> str | None:
        """Get or create a UI Agent AI instance for a user.

        Returns:
            The UI agent's email address if successful, None if failed.
        """
        # Check if we already have one
        if user_email in self._user_ui_agents:
            agent = self._user_ui_agents[user_email]
            # Verify it's still active
            if await self._is_agent_active(agent):
                return make_email_address(agent.agent_id, self.ui_agent_project_id)

        # Create new UI Agent AI instance
        try:
            # Generate unique instance ID using hash to avoid collisions
            import hashlib

            user_hash = hashlib.md5(user_email.encode()).hexdigest()[:8]
            instance_id = f"ui_{user_hash}"

            # Try to create agent - if it already exists, that's fine
            agent_session: Any = None
            try:
                agent_session = await self.agent_manager.create_agent(
                    project_id=self.ui_agent_project_id,
                    agent_type="ui",  # standardized agent type name
                    instance_id=instance_id,
                    template_vars={
                        "user_email": user_email,
                        "user_id": user_email.split("@")[0],
                        "project_path": str(self.UI_AGENTS_PROJECT_PATH),
                    },
                )
            except Exception as e:
                if "already exists" in str(e):
                    # Agent already exists, that's fine - we'll use it
                    logger.info(f"UI Agent already exists for user: {user_email}")

                    # The agent exists, so we can use it even though we don't have a reference
                    # The agent will receive mail at its email address
                    # Create a mock agent session object
                    class MockSession:
                        def __init__(self, agent_id: str, project_id: str):
                            self.agent_id = agent_id
                            self.project_id = project_id

                    agent_session = MockSession(instance_id, self.ui_agent_project_id)
                else:
                    raise

            if agent_session:
                self._user_ui_agents[user_email] = agent_session
                ui_agent_email = make_email_address(
                    agent_session.agent_id, self.ui_agent_project_id
                )

                # Register UI shortcuts for this agent if the method exists
                if hasattr(self._shortcuts_service, "register_shortcuts_for_ui_agent"):
                    self._shortcuts_service.register_shortcuts_for_ui_agent(
                        ui_agent_email
                    )

                logger.info(f"Created UI Agent AI for user: {user_email}")
                return ui_agent_email

        except Exception as e:
            logger.error(f"Failed to create UI Agent AI: {e}")

        return None

    async def _is_agent_active(self, agent: AgentSession) -> bool:
        """Check if an agent is still active."""
        try:
            # Check if agent exists by trying to get from sessions
            if hasattr(self.agent_manager, "sessions"):
                project_sessions = self.agent_manager.sessions.get(agent.project_id, {})
                if agent.agent_id in project_sessions:
                    return True
            return False
        except Exception:
            return False

    async def handle_mail_notification(self, mail: Mail) -> bool:
        """Handle mail notification for a user.

        This should be called by the mailbox when mail arrives for a user.

        Args:
            mail: Mail message to deliver to user

        Returns:
            True if delivered, False if no WebSocket connection
        """
        user_email = mail.to_address

        if user_email in self._websocket_connections:
            websocket = self._websocket_connections[user_email]
            await self._send_mail_notification(websocket, mail)
            logger.info(f"Delivered mail to {user_email}: {mail.subject}")
            return True
        else:
            logger.debug(f"No WebSocket connection for: {user_email}")
            return False

    async def _send_mail_notification(self, websocket: WebSocket, mail: Mail) -> None:
        """Send mail notification via WebSocket."""
        try:
            notification = self._format_mail_notification(mail)

            # Send via WebSocket
            import json

            await websocket.send_text(json.dumps(notification))
            logger.debug(f"Sent mail notification to frontend: {mail.to_address}")

        except Exception as e:
            logger.error(f"Failed to send mail notification: {e}")

    def _format_mail_notification(self, mail: Mail) -> dict[str, Any]:
        """Format mail as WebSocket notification."""
        notification: dict[str, Any] = {
            "type": "mail_notification",
            "message_id": mail.message_id,
            "from": mail.from_address,
            "to": mail.to_address,
            "subject": mail.subject,
            "body": mail.body,
            "timestamp": (
                mail.timestamp.isoformat()
                if mail.timestamp
                else datetime.now(timezone.utc).isoformat()
            ),
            "priority": (
                mail.priority.value
                if hasattr(mail.priority, "value")
                else mail.priority
            ),
            "metadata": mail.metadata,
        }

        # Find original frontend Message-ID for correlation
        original_frontend_id = self._find_original_frontend_message_id(mail)

        if original_frontend_id:
            # Restore correlation with original frontend message
            notification["in_reply_to"] = original_frontend_id
            logger.info(
                f"Restored In-Reply-To to original frontend ID: {original_frontend_id}"
            )
        elif hasattr(mail, "in_reply_to") and mail.in_reply_to:
            notification["in_reply_to"] = mail.in_reply_to
            logger.info(f"Setting In-Reply-To header: {mail.in_reply_to}")
        else:
            logger.info(f"No In-Reply-To header on mail from {mail.from_address}")

        if hasattr(mail, "references") and mail.references:
            # Ensure references is a list
            references = mail.references
            if isinstance(references, list):
                notification["references"] = references
            else:
                notification["references"] = [references]  # type: ignore[unreachable]

        return notification

    def _find_original_frontend_message_id(self, mail: Mail) -> str | None:
        """Find the original frontend Message-ID using conversation context tracking.

        This method looks for the original frontend Message-ID in several places:
        1. Conversation context (primary method - works even when AI agents don't preserve threading)
        2. Metadata (for direct replies from agents we forwarded to)
        3. References chain (traverse back to find frontend domain)
        4. In-Reply-To chain (if we need to look up parent messages)

        Args:
            mail: The mail message to analyze

        Returns:
            Original frontend Message-ID if found, None otherwise
        """
        try:
            # Primary method: Use conversation context tracking
            # This works even when AI agents create fresh messages without threading
            context_id = self._find_conversation_context_for_reply(mail)
            if context_id:
                return context_id

            # Fallback method 1: Check if we stored it in metadata
            if mail.metadata and "original_frontend_message_id" in mail.metadata:
                original_id = mail.metadata["original_frontend_message_id"]
                logger.info(f"Found original frontend ID in metadata: {original_id}")
                return original_id if isinstance(original_id, str) else None

            # Fallback method 2: Check references chain for frontend domain (@ui.mindswarm)
            if hasattr(mail, "references") and mail.references:
                for ref_id in reversed(mail.references):  # Start from oldest
                    if "@ui.mindswarm" in ref_id:
                        logger.info(f"Found frontend ID in references: {ref_id}")
                        return ref_id

            # Fallback method 3: Check In-Reply-To if it's from frontend domain
            if hasattr(mail, "in_reply_to") and mail.in_reply_to:
                if "@ui.mindswarm" in mail.in_reply_to:
                    logger.info(f"Found frontend ID in In-Reply-To: {mail.in_reply_to}")
                    return mail.in_reply_to

            logger.debug(
                f"No original frontend Message-ID found for mail from {mail.from_address}"
            )
            return None

        except Exception as e:
            logger.error(f"Error finding original frontend Message-ID: {e}")
            return None

    def _store_conversation_context(
        self, user_email: str, frontend_message_id: str, context: ConversationContext
    ) -> None:
        """Store conversation context for a user's message."""
        if user_email not in self._conversation_contexts:
            self._conversation_contexts[user_email] = {}

        self._conversation_contexts[user_email][frontend_message_id] = context
        logger.info(
            f"Stored conversation context for user {user_email}, message {frontend_message_id}"
        )

    def _find_conversation_context_for_reply(self, mail: Mail) -> str | None:
        """Find the original frontend Message-ID for a reply from an agent.

        This method looks for conversation context by:
        1. Checking metadata for conversation_user and original_frontend_message_id
        2. Looking for recent conversations for the user this mail is addressed to
        3. Matching based on subject or content similarity

        Args:
            mail: Reply mail from an agent

        Returns:
            Original frontend Message-ID if found, None otherwise
        """
        try:
            # Method 1: Check metadata first
            if mail.metadata:
                user_email = mail.metadata.get("conversation_user")
                original_id = mail.metadata.get("original_frontend_message_id")

                if user_email and original_id:
                    # Verify this context still exists
                    if (
                        user_email in self._conversation_contexts
                        and original_id in self._conversation_contexts[user_email]
                    ):
                        logger.info(
                            f"Found conversation context via metadata: {original_id}"
                        )
                        return original_id if isinstance(original_id, str) else None

            # Method 2: Look for the user this mail is being sent to
            recipient_email = mail.to_address
            if recipient_email in self._conversation_contexts:
                contexts = self._conversation_contexts[recipient_email]

                # For now, use the most recent conversation
                # TODO: Could implement more sophisticated matching based on subject/content
                if contexts:
                    latest_context = max(
                        contexts.items(), key=lambda x: x[1]["timestamp"]
                    )
                    original_id = latest_context[
                        0
                    ]  # The key is the frontend message ID
                    logger.info(
                        f"Found conversation context via recent conversation: {original_id}"
                    )
                    return original_id

            # Method 3: Check if this mail has references to our stored contexts
            if hasattr(mail, "references") and mail.references:
                for _, contexts in self._conversation_contexts.items():
                    for frontend_id in contexts:
                        if frontend_id in mail.references:
                            logger.info(
                                f"Found conversation context via references: {frontend_id}"
                            )
                            return frontend_id

            logger.debug(
                f"No conversation context found for reply from {mail.from_address}"
            )
            return None

        except Exception as e:
            logger.error(f"Error finding conversation context: {e}")
            return None

    async def create_ui_agent_for_session(
        self, user_id: str, email_address: str
    ) -> str | None:
        """Create a UI Agent AI for a session (called during WebSocket connection).

        Returns:
            The email address of the created UI agent, or None if creation failed.
        """
        try:
            ui_agent_email = await self._get_or_create_ui_agent(email_address)
            return ui_agent_email
        except Exception as e:
            logger.error(f"Failed to create UI Agent for session: {e}")
            return None

    async def cleanup_ui_agent_for_session(self, user_id: str) -> bool:
        """Cleanup when a session ends (placeholder - agents manage their own lifecycle)."""
        # Agents manage their own lifecycle through the agent manager
        # Just remove from our tracking
        email = None
        for email_addr, _ in self._user_ui_agents.items():
            if email_addr.startswith(user_id):
                email = email_addr
                break

        if email and email in self._user_ui_agents:
            del self._user_ui_agents[email]
            logger.info(f"Removed UI Agent tracking for: {email}")

        return True

    async def shutdown(self) -> None:
        """Shutdown the UI Agent service."""
        logger.info("Shutting down UI Agent service")
        # Clear all connections
        self._websocket_connections.clear()
        self._user_ui_agents.clear()
