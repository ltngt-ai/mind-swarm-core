"""
mindswarm.extensions.mailbox - Agent mailbox system extension

This extension provides inter-agent communication:
- Mailbox system
- Message tools
- Notifications
"""

from .mail_result import MailError, MailErrorType, MailResult, MailSuccess
from .mailbox import (
    Mail,
    MailboxSystem,
    MessagePriority,
    MessageStatus,
    get_mailbox,
    make_email_address,
    parse_email_address,
    reset_mailbox,
    set_mailbox,
    validate_email_address,
)
from .mailbox_registry import MailboxInfo, MailboxRegistry
from .persistent_mailbox_registry import PersistentMailboxRegistry

__all__ = [
    "Mail",
    "MailboxInfo",
    "MailboxRegistry",
    "MailboxSystem",
    "MailError",
    "MailErrorType",
    "MailResult",
    "MailSuccess",
    "MessagePriority",
    "MessageStatus",
    "PersistentMailboxRegistry",
    "get_mailbox",
    "make_email_address",
    "parse_email_address",
    "reset_mailbox",
    "set_mailbox",
    "validate_email_address",
]
