"""
Core communication system for MindSwarm.

This module provides the RFC2822-compliant mail system that enables
agent-to-agent communication. All agent interactions flow through
this mail protocol, ensuring consistent message handling and traceability.

Key Components:
- Mail: RFC2822-compliant message format
- MailboxSystem: Central mail routing and delivery
- MailResult: Type-safe result handling
- MailboxRegistry: Mailbox validation and lookup
"""

from .mail_result import MailResult, MailSuccess, MailError, MailErrorType
from .mailbox import (
    Mail,
    MailboxSystem,
    MessagePriority,
    MessageStatus,
    get_mailbox,
    reset_mailbox,
    parse_email_address,
    make_email_address,
    validate_email_address,
    is_external_address,
)
from .mailbox_registry import MailboxRegistry, MailboxInfo
from .consuming_handler import (
    ConsumeDecision,
    ConsumeResult,
    ConsumingHandler,
    ConsumingHandlerRegistry,
)
from .notification import MailNotificationMixin, get_mail_notification

__all__ = [
    # Core types
    "Mail",
    "MailboxSystem",
    "MessagePriority",
    "MessageStatus",
    
    # Result types
    "MailResult",
    "MailSuccess",
    "MailError",
    "MailErrorType",
    
    # Registry
    "MailboxRegistry",
    "MailboxInfo",
    
    # Utilities
    "get_mailbox",
    "reset_mailbox",
    "parse_email_address",
    "make_email_address",
    "validate_email_address",
    "is_external_address",
    
    # Consuming handlers
    "ConsumeDecision",
    "ConsumeResult",
    "ConsumingHandler",
    "ConsumingHandlerRegistry",
    
    # Notifications
    "MailNotificationMixin",
    "get_mail_notification",
]
