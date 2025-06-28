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
    MessagePriority,
    MessageStatus,
    get_mailbox,
    make_email_address,
    parse_email_address,
    reset_mailbox,
    validate_email_address,
)

__all__ = [
    "Mail",
    "MailError",
    "MailErrorType",
    "MailResult",
    "MailSuccess",
    "MessagePriority",
    "MessageStatus",
    "get_mailbox",
    "make_email_address",
    "parse_email_address",
    "reset_mailbox",
    "validate_email_address",
]
