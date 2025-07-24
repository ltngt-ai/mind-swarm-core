"""
Module: mindswarm/agents/mailbox.py
Purpose: AI agent implementation for specialized task handling

Universal Mailbox System for Agent and User Communication.
Provides a standardized way for agents to send and receive messages.

Key Components:
- MessagePriority: Message priority levels.
- MessageStatus: Message delivery status.
- Mail: A mail message in the system.
- get_mailbox(): Get the global mailbox system instance.
- reset_mailbox(): Reset the mailbox system (mainly for testing).

Usage:
    messagepriority = MessagePriority()

Dependencies:
- logging
- dataclasses
- uuid

Related:
- See docs/agent-e-consolidated-implementation.md
- See docs/archive/refactor_tracking/REFACTOR_CODE_MAP_SUMMARY.md
- See docs/archive/phase2_consolidation/agent-e-implementation-summary.md

"""

import re
import threading
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parseaddr
from enum import Enum
from typing import Any

from mind_swarm.core.logging import get_logger
from mind_swarm.utils.constants import get_mindswarm_domain

from .consuming_handler import ConsumeDecision, ConsumingHandlerRegistry
from .mail_result import MailError, MailErrorType, MailResult, MailSuccess
from .mailbox_registry import MailboxRegistry

logger = get_logger(__name__)

# RFC 2822 compliant email pattern for common use cases
# Note: Added underscore to domain part to support Mind-Swarm format
EMAIL_PATTERN = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9._-]+\.[a-zA-Z]{2,}$")


def generate_message_id() -> str:
    """Generate a message ID in RFC 2822 format.

    Returns:
        Message ID in RFC 2822 format
    """
    import uuid

    return f"<{uuid.uuid4()}@{get_mindswarm_domain()}>"


def validate_email_address(email: str) -> bool:
    """Validate email address according to RFC 2822.

    This function provides basic RFC 2822 email validation using Python's
    email.utils.parseaddr combined with regex validation for common patterns.

    Note: This validation covers most common email formats but has known limitations:
    - Does not support quoted local parts (e.g., "user name"@example.com)
    - Does not support comments in addresses
    - Does not validate internationalized domain names (IDN)
    - Simplified regex pattern for performance

    For full RFC 2822 compliance, see: https://tools.ietf.org/html/rfc2822

    Args:
        email: Email address to validate

    Returns:
        True if valid, False otherwise
    """
    if not email:
        return False

    # Check for spaces in the original email (parseaddr removes them)
    if " " in email.strip():
        return False

    # Check for consecutive dots or dots at start/end of parts
    if ".." in email or email.startswith(".") or email.endswith("."):
        return False
    if "@." in email or ".@" in email:
        return False

    # Use email.utils.parseaddr for RFC 2822 parsing
    name, addr = parseaddr(email)

    # Check that we got an address and it contains @
    if not addr or "@" not in addr:
        return False

    # Additional validation with regex for common patterns
    return bool(EMAIL_PATTERN.match(addr))


class MessagePriority(Enum):
    """Message priority levels."""

    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class MessageStatus(Enum):
    """Message delivery status."""

    UNREAD = "unread"
    READ = "read"
    REPLIED = "replied"
    ARCHIVED = "archived"


@dataclass
class Mail:
    """RFC 2822 compliant email message for agent communication.

    Follows RFC 2822 - Internet Message Format that LLMs inherently understand:
    - Addresses: agent-id@project.server.mind-swarm.ai (RFC 2822 addr-spec)
    - Headers: Standard RFC 2822 headers (From, To, Subject, Date, Message-ID, etc.)
    - Threading: In-Reply-To and References headers for conversation threads
    - Format: Headers and body separated by blank line (CRLF in RFC 2822)

    The familiar email format leverages LLMs' training on billions of RFC 2822 messages.
    """

    # Required RFC Headers
    from_address: str  # agent-51@project.server.mind-swarm.ai
    to_address: str  # agent-99@project.server.mind-swarm.ai
    subject: str

    # Message Content
    body: str  # Plain text or structured content

    # Optional RFC Headers
    reply_to: str | None = None  # For easy replies
    cc: list[str] = field(default_factory=list)  # Carbon copy
    bcc: list[str] = field(default_factory=list)  # Blind carbon copy
    in_reply_to: str | None = None  # Message ID this replies to
    references: list[str] = field(default_factory=list)  # Thread history

    # Mind-Swarm Extensions
    message_id: str = field(default_factory=lambda: generate_message_id())
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    priority: MessagePriority = MessagePriority.NORMAL
    status: MessageStatus = MessageStatus.UNREAD
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert mail to dictionary."""
        return {
            "message_id": self.message_id,
            "from": self.from_address,
            "to": self.to_address,
            "subject": self.subject,
            "body": self.body,
            "reply_to": self.reply_to,
            "cc": self.cc,
            "bcc": self.bcc,
            "in_reply_to": self.in_reply_to,
            "references": self.references,
            "priority": self.priority.value,
            "timestamp": self.timestamp.isoformat(),
            "status": self.status.value,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Mail":
        """Create mail from dictionary."""
        return cls(
            message_id=data.get(
                "message_id", f"<{uuid.uuid4()}@{get_mindswarm_domain()}>"
            ),
            from_address=data.get("from", data.get("from_address", "")),
            to_address=data.get("to", data.get("to_address", "")),
            subject=data.get("subject", ""),
            body=data.get("body", ""),
            reply_to=data.get("reply_to"),
            cc=data.get("cc", []),
            bcc=data.get("bcc", []),
            in_reply_to=data.get("in_reply_to"),
            references=data.get("references", []),
            priority=MessagePriority(data.get("priority", "normal")),
            timestamp=(
                datetime.fromisoformat(data["timestamp"])
                if "timestamp" in data
                else datetime.now(timezone.utc)
            ),
            status=MessageStatus(data.get("status", "unread")),
            metadata=data.get("metadata", {}),
        )


# Email Address Helpers
def parse_email_address(address: str) -> tuple[str, str]:
    """Parse RFC email address into agent_id and project.

    Args:
        address: Email like 'agent-51@test_project.server.mind-swarm.ai'

    Returns:
        Tuple of (agent_id, project_id)

    Example:
        'agent-51@test_project.server.mind-swarm.ai' -> ('agent-51', 'test_project')
        'ui-agent@ui_agents.server.mind-swarm.ai' -> ('ui-agent', 'ui_agents')
    """
    if not validate_email_address(address):
        raise ValueError(f"Invalid email address: '{address}'")

    # Split into local and domain parts
    local_part, domain = address.split("@", 1)

    # Extract project from subdomain
    # Format: project.configured-domain
    configured_domain = get_mindswarm_domain()
    if not domain.endswith(configured_domain):
        raise ValueError(
            f"Invalid Mind-Swarm domain: '{domain}' (expected to end with '{configured_domain}')"
        )

    # Remove the configured domain suffix to get the project_id
    prefix = domain[: -len(configured_domain)].rstrip(".")
    if not prefix:
        raise ValueError(f"No project ID found in domain: '{domain}'")

    project_id = prefix
    return local_part, project_id


def make_email_address(agent_id: str, project_id: str) -> str:
    """Create RFC email address from agent and project IDs.

    Args:
        agent_id: Agent identifier (e.g., 'agent-51')
        project_id: Project identifier (e.g., 'test_project')

    Returns:
        Email address like 'agent-51@test_project.server.mind-swarm.ai'
    """
    return f"{agent_id}@{project_id}.{get_mindswarm_domain()}"


def is_external_address(address: str) -> bool:
    """Check if email address is for external user.

    External addresses use the 'external' subdomain.
    Example: 'user-123@external.server.mind-swarm.ai'
    """
    try:
        _, project_id = parse_email_address(address)
        return project_id == "external"
    except ValueError:
        return False


class MailboxSystem:
    """Centralized mailbox system for all agents and users.

    AGENT PATTERN: This is the ONLY place that wakes IDLE agents.
    When mail arrives for an IDLE agent, we wake it with "You have mail".
    NO OTHER system should change agent states or pump agents.
    """

    def __init__(self, registry: MailboxRegistry | None = None) -> None:
        """Initialize the mailbox system.

        Args:
            registry: Optional custom mailbox registry (e.g., PersistentMailboxRegistry).
                     If not provided, uses basic in-memory MailboxRegistry.
        """
        # Thread lock for atomic operations
        self._lock = threading.RLock()  # RLock allows re-entry by same thread

        # Each agent has their own inbox - keyed by email address
        self._inboxes: dict[str, list[Mail]] = defaultdict(list)
        # Message archive for history
        self._archive: list[Mail] = []
        # Notification callbacks
        self._notification_handlers: dict[str, Any] = {}

        # Agent wake handler - set by agent manager
        self._agent_wake_handler: Callable[[str], Awaitable[None]] | None = None

        # Mailbox registry for validation - use provided or create default
        self._registry = registry or MailboxRegistry()

        # Consuming handler registry for fast-path operations
        self._consuming_handlers = ConsumingHandlerRegistry()

    def send_mail(self, mail: Mail) -> MailResult:
        """Send a mail message.

        Args:
            mail: The mail to send (RFC-compliant email addresses)

        Returns:
            MailSuccess with message ID or MailError with details
        """
        logger.debug(
            f"[MAILBOX] send_mail called: from={mail.from_address}, to={mail.to_address}, subject='{mail.subject}'"
        )
        logger.debug(f"[MAILBOX] Mail body: '{mail.body}'")
        logger.debug(f"[MAILBOX] Mail ID: {mail.message_id}")
        logger.debug(f"[MAILBOX] Mail metadata: {mail.metadata}")

        # Validate recipient
        recipient = mail.to_address
        if not recipient:
            return MailError(
                error_type=MailErrorType.INVALID_FORMAT,
                message="Recipient cannot be empty. Use a valid email address.",
            )

        # Validate email format
        if not validate_email_address(recipient):
            return MailError(
                error_type=MailErrorType.INVALID_FORMAT,
                message=f"Invalid recipient: '{recipient}'. Must be a valid RFC 2822 email address like 'agent-51@project.local.mind_swarm.ai'.",
            )

        # Check if recipient mailbox is registered
        if not self._registry.is_registered(recipient):
            return MailError(
                error_type=MailErrorType.RECIPIENT_NOT_FOUND,
                message=f"No mailbox registered for {recipient}. Please check the address and try again.",
                details={"attempted_recipient": recipient},
            )

        # Automatically set reply-to if not set
        if not mail.reply_to:
            mail.reply_to = mail.from_address

        # Check consuming handlers first
        logger.debug(f"[MAILBOX] Checking consuming handlers for '{recipient}'")
        consume_result = self._consuming_handlers.process(recipient, mail)
        logger.debug(f"[MAILBOX] Consuming handler result: {consume_result}")

        if consume_result and consume_result.decision == ConsumeDecision.CONSUME:
            # Mail was consumed by handler
            logger.info(
                f"[MAILBOX] Mail consumed by handler for '{recipient}': {mail.subject}"
            )

            # Archive the consumed mail for history
            self._archive.append(mail)

            # Send response if handler provided one
            if consume_result.response_mail:
                logger.debug("[MAILBOX] Sending response from consuming handler")
                response_result = self.send_mail(consume_result.response_mail)
                if isinstance(response_result, MailError):
                    logger.error(
                        f"[MAILBOX] Failed to send consuming handler response: {response_result.message}"
                    )

            # Return success - mail was handled
            return MailSuccess(message_id=mail.message_id)

        # Normal mail delivery - add to recipient's inbox
        logger.debug(f"[MAILBOX] Adding mail to inbox for '{recipient}'")

        # Atomic update of inbox and archive
        with self._lock:
            self._inboxes[recipient].append(mail)
            # Archive for history - inside lock to prevent race conditions
            self._archive.append(mail)

        # Log the message
        logger.debug(
            f"[MAILBOX] Mail sent: {mail.from_address} → {recipient}: {mail.subject}"
        )

        # Trace message flow
        try:
            from mind_swarm.core.message_flow_tracer import trace_mail_sent

            trace_mail_sent(
                mail_id=mail.message_id,
                from_agent=mail.from_address,
                to_agent=recipient,
                subject=mail.subject,
                channel=mail.metadata.get("channel") if mail.metadata else None,
            )
        except Exception as e:
            logger.debug(f"Failed to trace mail flow: {e}")

        # AGENT PATTERN: Wake IDLE agents when mail arrives
        # This is the ONLY place agents are woken up
        # Handle CC recipients
        if mail.cc:
            logger.debug(f"[MAILBOX] Processing {len(mail.cc)} CC recipients")
            for cc_recipient in mail.cc:
                if validate_email_address(cc_recipient):
                    # Create a copy for CC recipient (they can see other recipients)
                    cc_mail = Mail(
                        from_address=mail.from_address,
                        to_address=cc_recipient,
                        subject=mail.subject,
                        body=mail.body,
                        reply_to=mail.reply_to,
                        cc=mail.cc,  # CC recipients see the CC list
                        # BCC is NOT included in copies
                        in_reply_to=mail.in_reply_to,
                        references=mail.references,
                        priority=mail.priority,
                        metadata={**mail.metadata, "original_to": mail.to_address}
                        if mail.metadata
                        else {"original_to": mail.to_address},
                    )
                    # Recursively send (will handle wake, notifications, etc)
                    self.send_mail(cc_mail)
                else:
                    logger.warning(f"[MAILBOX] Invalid CC address: {cc_recipient}")

        # Handle BCC recipients
        if mail.bcc:
            logger.debug(f"[MAILBOX] Processing {len(mail.bcc)} BCC recipients")
            for bcc_recipient in mail.bcc:
                if validate_email_address(bcc_recipient):
                    # Create a copy for BCC recipient (they don't see other BCC recipients)
                    bcc_mail = Mail(
                        from_address=mail.from_address,
                        to_address=bcc_recipient,
                        subject=mail.subject,
                        body=mail.body,
                        reply_to=mail.reply_to,
                        cc=mail.cc,  # BCC recipients see the CC list
                        # BCC list is NOT included
                        in_reply_to=mail.in_reply_to,
                        references=mail.references,
                        priority=mail.priority,
                        metadata={**mail.metadata, "original_to": mail.to_address}
                        if mail.metadata
                        else {"original_to": mail.to_address},
                    )
                    # Recursively send (will handle wake, notifications, etc)
                    self.send_mail(bcc_mail)
                else:
                    logger.warning(f"[MAILBOX] Invalid BCC address: {bcc_recipient}")

        # IMPORTANT: Wake handler is called AFTER mail is safely in inbox to avoid race conditions
        if self._agent_wake_handler is not None and not is_external_address(recipient):
            logger.info(
                f"[MAILBOX_WAKE] Agent wake handler exists for '{recipient}', checking if wake needed"
            )
            try:
                import asyncio

                # Create a new event loop if needed for sync context
                try:
                    asyncio.get_running_loop()
                    # We're in an async context, create a task
                    logger.info(f"[MAILBOX_WAKE] Creating wake task for '{recipient}'")
                    # _agent_wake_handler is async function, call it to get coroutine
                    coro = self._agent_wake_handler(recipient)
                    task: asyncio.Task[None] = asyncio.create_task(coro)  # type: ignore[arg-type]
                    logger.info(
                        f"[MAILBOX_WAKE] Wake task created for '{recipient}': {task}"
                    )
                except RuntimeError:
                    # No event loop, we're in sync context
                    # This shouldn't happen as send_mail is typically called from async context
                    logger.warning(
                        f"[MAILBOX_WAKE] No event loop available to wake agent '{recipient}'"
                    )
            except Exception as e:
                logger.error(
                    f"[MAILBOX_WAKE] Failed to wake agent '{recipient}': {e}",
                    exc_info=True,
                )
        else:
            if not self._agent_wake_handler:
                logger.warning(
                    f"[MAILBOX_WAKE] No agent wake handler set - cannot wake '{recipient}'"
                )
            if is_external_address(recipient):
                logger.debug(
                    f"[MAILBOX_WAKE] '{recipient}' is external address - no wake needed"
                )

        # Trigger notification handlers after wake (less critical than wake)
        if recipient in self._notification_handlers:
            logger.debug(f"[MAILBOX] Triggering notification handler for '{recipient}'")
            logger.debug(
                f"[MAILBOX] Mail details - from: {mail.from_address}, subject: {mail.subject}"
            )
            try:
                handler = self._notification_handlers[recipient]
                # Check if handler is async and handle appropriately
                import inspect

                if inspect.iscoroutinefunction(handler):
                    # Create async task for async handlers
                    asyncio.create_task(handler(mail))
                else:
                    # Call sync handlers directly
                    handler(mail)
            except Exception as e:
                logger.error(
                    f"[MAILBOX] Notification handler failed for '{recipient}': {e}"
                )
        else:
            logger.debug(f"[MAILBOX] No notification handler for '{recipient}'")
            logger.debug(
                f"[MAILBOX] Registered handlers: {list(self._notification_handlers.keys())}"
            )

        return MailSuccess(message_id=mail.message_id)

    def check_mail(self, email_address: str) -> list[Mail]:
        """Check mailbox for new messages.

        This operation is atomic - it retrieves unread messages and marks them as read
        in a single operation, preventing race conditions where multiple consumers
        might get the same "unread" message.

        Args:
            email_address: Agent's email address

        Returns:
            List of unread messages (now marked as read)

        Raises:
            ValueError: If email address is invalid
        """
        logger.debug(f"[MAILBOX] check_mail called for: '{email_address}'")

        # Validate email
        if not validate_email_address(email_address):
            raise ValueError(f"Invalid email address: '{email_address}'")

        recipient = email_address

        # Truly minimal work inside the lock for performance
        with self._lock:
            # Take a snapshot of the inbox and clear unread messages atomically
            inbox_snapshot = list(self._inboxes[recipient])
            new_inbox = []
            unread = []

            for mail in inbox_snapshot:
                if mail.status == MessageStatus.UNREAD:
                    mail.status = MessageStatus.READ
                    unread.append(mail)
                    new_inbox.append(
                        mail
                    )  # Keep the message in inbox after marking as read
                else:
                    new_inbox.append(mail)

            # Update inbox with all messages (both newly read and previously read)
            self._inboxes[recipient] = new_inbox
            inbox_size_before = len(inbox_snapshot)

        # Do all logging outside the lock
        for mail in unread:
            logger.info(
                f"[MAILBOX] Removed UNREAD message {mail.message_id} from inbox"
            )
        for mail in new_inbox[:5]:  # Log first 5 to avoid spam
            logger.info(
                f"[MAILBOX] Kept READ message {mail.message_id} in inbox (status={mail.status})"
            )
        if len(new_inbox) > 5:
            logger.info(f"[MAILBOX] ... and {len(new_inbox) - 5} more READ messages")

        logger.info(
            f"[MAILBOX] Inbox size: {inbox_size_before} -> {len(new_inbox)} (removed {len(unread)} messages)"
        )
        logger.debug(f"[MAILBOX] Found {len(unread)} unread messages for '{recipient}'")

        # Log details of unread messages
        for idx, mail in enumerate(unread):
            logger.debug(
                f"[MAILBOX] Unread message {idx}: id={mail.message_id}, from={mail.from_address}, subject='{mail.subject}'"
            )
            logger.debug(f"[MAILBOX] Unread message {idx} body: '{mail.body}'")
            logger.debug(f"[MAILBOX] Marked message {mail.message_id} as READ")

            # Trace mail received
            try:
                from mind_swarm.core.message_flow_tracer import trace_mail_received

                trace_mail_received(
                    mail_id=mail.message_id,
                    by_agent=email_address,
                    from_agent=mail.from_address,
                    subject=mail.subject,
                )
            except Exception as e:
                logger.debug(f"Failed to trace mail received: {e}")

        if len(unread) > 0:
            logger.debug(f"[MAILBOX] Read {len(unread)} messages for '{recipient}'")
        else:
            logger.debug(f"[MAILBOX] No unread messages for '{recipient}'")

        return unread

    def get_all_mail(
        self,
        email_address: str,
        include_read: bool = True,
        include_archived: bool = False,
    ) -> list[Mail]:
        """Get all mail for an agent.

        Args:
            email_address: Agent's email address
            include_read: Include read messages
            include_archived: Include archived messages

        Returns:
            List of mail messages
        """
        if not validate_email_address(email_address):
            raise ValueError(f"Invalid email address: '{email_address}'")

        inbox = self._inboxes[email_address]

        result = []
        for mail in inbox:
            if mail.status == MessageStatus.ARCHIVED and not include_archived:
                continue
            if mail.status == MessageStatus.READ and not include_read:
                continue
            result.append(mail)

        return result

    def has_unread_mail(self, email_address: str) -> bool:
        """Check if agent has unread mail.

        Args:
            email_address: Agent's email address

        Returns:
            True if there are unread messages
        """
        if not validate_email_address(email_address):
            raise ValueError(f"Invalid email address: '{email_address}'")

        with self._lock:
            return any(
                mail.status == MessageStatus.UNREAD
                for mail in self._inboxes[email_address]
            )

    def get_unread_count(self, email_address: str) -> int:
        """Get count of unread messages.

        Args:
            email_address: Agent's email address

        Returns:
            Number of unread messages
        """
        if not validate_email_address(email_address):
            raise ValueError(f"Invalid email address: '{email_address}'")

        with self._lock:
            return sum(
                1
                for mail in self._inboxes[email_address]
                if mail.status == MessageStatus.UNREAD
            )

    def reply_to_mail(self, original_message_id: str, reply: Mail) -> str:
        """Reply to a mail message.

        Args:
            original_message_id: ID of message being replied to
            reply: The reply mail

        Returns:
            Reply message ID
        """
        # Set reply_to field
        reply.reply_to = original_message_id

        # Find original message to update status
        for inbox in self._inboxes.values():
            for mail in inbox:
                if mail.message_id == original_message_id:
                    mail.status = MessageStatus.REPLIED
                    break

        # Send the reply
        result = self.send_mail(reply)
        if isinstance(result, MailSuccess):
            return result.message_id
        else:
            raise ValueError(
                f"Failed to send reply: {result.message if isinstance(result, MailError) else 'Unknown error'}"
            )

    def get_mail(self, message_id: str) -> Mail | None:
        """Get a specific mail message by ID.

        Args:
            message_id: ID of the message to retrieve

        Returns:
            Mail object if found, None otherwise
        """
        logger.debug(f"[MAILBOX] Looking for message: {message_id}")

        # Search all inboxes for the message
        for email, inbox in self._inboxes.items():
            logger.debug(
                f"[MAILBOX] Checking inbox for {email}, has {len(inbox)} messages"
            )
            for mail in inbox:
                logger.debug(f"[MAILBOX] Comparing {mail.message_id} with {message_id}")
                if mail.message_id == message_id:
                    logger.debug(f"[MAILBOX] Found message in inbox of {email}")
                    return mail

        # Check archive too
        logger.debug(f"[MAILBOX] Checking archive, has {len(self._archive)} messages")
        for mail in self._archive:
            if mail.message_id == message_id:
                logger.debug("[MAILBOX] Found message in archive")
                return mail

        logger.warning(f"[MAILBOX] Message not found: {message_id}")
        return None

    def archive_mail(self, message_id: str) -> bool:
        """Archive a mail message.

        Args:
            message_id: ID of message to archive

        Returns:
            True if message was archived
        """
        for inbox in self._inboxes.values():
            for mail in inbox:
                if mail.message_id == message_id:
                    mail.status = MessageStatus.ARCHIVED
                    self._archive.append(mail)
                    return True
        return False

    # Domain handlers removed - using standard email format now

    def register_notification_handler(
        self, email_address: str, handler: Callable[[Mail], Any]
    ) -> None:
        """Register a notification handler for new mail.

        Args:
            email_address: Agent's email address
            handler: Callback function that takes a Mail object
        """
        if not validate_email_address(email_address):
            raise ValueError(f"Invalid email address: '{email_address}'")

        self._notification_handlers[email_address] = handler

    def register_consuming_handler(
        self, email_address: str, handler: Callable[[Mail], Any], priority: int = 0
    ) -> None:
        """Register a consuming notification handler for intercepting mail.

        Consuming handlers can intercept and process mail before it reaches
        the agent's inbox, enabling fast-path processing for simple operations.

        Args:
            email_address: Agent's email address to intercept mail for
            handler: Callback function that takes a Mail object and returns ConsumeResult
            priority: Handler priority (higher runs first)
        """
        if not validate_email_address(email_address):
            raise ValueError(f"Invalid email address: '{email_address}'")

        self._consuming_handlers.register(email_address, handler, priority)

    def unregister_consuming_handler(
        self, email_address: str, handler: Callable[[Mail], Any]
    ) -> bool:
        """Unregister a consuming notification handler.

        Args:
            email_address: Agent's email address
            handler: The handler to remove

        Returns:
            True if handler was found and removed
        """
        if not validate_email_address(email_address):
            raise ValueError(f"Invalid email address: '{email_address}'")

        return self._consuming_handlers.unregister(email_address, handler)

    def set_agent_wake_handler(self, handler: Callable[[str], Any]) -> None:
        """Set the handler for waking IDLE agents.

        AGENT PATTERN: This handler is called when mail arrives for an agent.
        It should check if the agent is IDLE and wake it with "You have mail".

        Args:
            handler: Async function that takes email_address and wakes the agent if IDLE
        """
        self._agent_wake_handler = handler
        logger.info("[MAILBOX] Agent wake handler registered")

    def register_mailbox(
        self,
        email_address: str,
        agent_id: str,
        project_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Register a mailbox in the registry.

        Args:
            email_address: Full email address
            agent_id: Agent identifier
            project_id: Project identifier
            metadata: Optional metadata
        """
        self._registry.register_mailbox(email_address, agent_id, project_id, metadata)

    def unregister_mailbox(self, email_address: str) -> bool:
        """Unregister a mailbox from the registry.

        Args:
            email_address: Email address to unregister

        Returns:
            True if unregistered, False if not found
        """
        return self._registry.unregister_mailbox(email_address)

    def get_registry(self) -> MailboxRegistry:
        """Get the mailbox registry instance.

        Returns:
            The mailbox registry
        """
        return self._registry

    def get_conversation_thread(self, message_id: str) -> list[Mail]:
        """Get all messages in a conversation thread.

        Args:
            message_id: Any message ID in the thread

        Returns:
            List of messages in chronological order
        """
        thread = []
        visited = set()

        def find_thread_messages(msg_id: str) -> None:
            if msg_id in visited:
                return
            visited.add(msg_id)

            # Find the message in any inbox
            for inbox in self._inboxes.values():
                for mail in inbox:
                    if mail.message_id == msg_id:
                        thread.append(mail)
                        # Follow reply chain backwards
                        if mail.reply_to:
                            find_thread_messages(mail.reply_to)
                        break

            # Find all replies to this message in all inboxes
            for inbox in self._inboxes.values():
                for mail in inbox:
                    if mail.reply_to == msg_id and mail.message_id not in visited:
                        find_thread_messages(mail.message_id)

        find_thread_messages(message_id)

        # Sort by timestamp
        thread.sort(key=lambda m: m.timestamp)

        return thread

    def get_recent_messages(
        self,
        email_address: str,
        limit: int = 10,
        include_read: bool = True,
        include_unread: bool = True,
    ) -> list[Mail]:
        """Get the most recent messages for an agent.

        Args:
            email_address: Agent's email address
            limit: Maximum number of messages to return
            include_read: Include read messages
            include_unread: Include unread messages

        Returns:
            List of recent messages, sorted by timestamp (newest first)
        """
        if not validate_email_address(email_address):
            raise ValueError(f"Invalid email address: '{email_address}'")

        with self._lock:
            inbox = self._inboxes[email_address]

            # Filter based on status
            filtered = []
            for mail in inbox:
                if mail.status == MessageStatus.UNREAD and include_unread:
                    filtered.append(mail)
                elif mail.status == MessageStatus.READ and include_read:
                    filtered.append(mail)

            # Sort by timestamp (newest first) and limit
            sorted_mail = sorted(filtered, key=lambda m: m.timestamp, reverse=True)
            return sorted_mail[:limit]

    def search_mail(
        self,
        email_address: str,
        query: str | None = None,
        from_address: str | None = None,
        subject_contains: str | None = None,
        body_contains: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 50,
    ) -> list[Mail]:
        """Search mail with various filters.

        Args:
            email_address: Agent's email address
            query: General search query (searches subject and body)
            from_address: Filter by sender
            subject_contains: Filter by subject containing text
            body_contains: Filter by body containing text
            start_date: Filter by messages after this date
            end_date: Filter by messages before this date
            limit: Maximum number of results

        Returns:
            List of matching messages, sorted by timestamp (newest first)
        """
        if not validate_email_address(email_address):
            raise ValueError(f"Invalid email address: '{email_address}'")

        with self._lock:
            inbox = self._inboxes[email_address]
            results = []

            for mail in inbox:
                # Apply filters
                if from_address and mail.from_address != from_address:
                    continue

                if (
                    subject_contains
                    and subject_contains.lower() not in mail.subject.lower()
                ):
                    continue

                if body_contains and body_contains.lower() not in mail.body.lower():
                    continue

                if query:
                    # General query searches both subject and body
                    query_lower = query.lower()
                    if (
                        query_lower not in mail.subject.lower()
                        and query_lower not in mail.body.lower()
                    ):
                        continue

                if start_date and mail.timestamp < start_date:
                    continue

                if end_date and mail.timestamp > end_date:
                    continue

                results.append(mail)

            # Sort by timestamp (newest first) and limit
            sorted_results = sorted(results, key=lambda m: m.timestamp, reverse=True)
            return sorted_results[:limit]


# Global mailbox instance
_mailbox_system = None


def get_mailbox() -> MailboxSystem:
    """Get the global mailbox system instance.

    AGENT PATTERN: The mailbox is the ONLY system that wakes IDLE agents.
    """
    global _mailbox_system
    if _mailbox_system is None:
        _mailbox_system = MailboxSystem()
    return _mailbox_system


def set_mailbox(mailbox: MailboxSystem) -> None:
    """Set the global mailbox system instance.

    This is used during server initialization to inject a mailbox
    with a persistent registry.

    Args:
        mailbox: The mailbox system to use globally
    """
    global _mailbox_system
    _mailbox_system = mailbox


def reset_mailbox() -> None:
    """Reset the mailbox system (mainly for testing)."""
    global _mailbox_system
    _mailbox_system = None
