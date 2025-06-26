"""
Message flow tracing utilities for debugging and monitoring.

This module provides functions to trace the flow of messages through
the MindSwarm system for debugging and observability.
"""

from typing import Optional, Any
import logging

logger = logging.getLogger(__name__)


def trace_mail_sent(
    mail_id: str,
    from_agent: str,
    to_agent: str,
    subject: str,
    channel: Optional[str] = None
) -> None:
    """
    Trace a mail message being sent.
    
    Args:
        mail_id: Unique message identifier
        from_agent: Sender's email address
        to_agent: Recipient's email address
        subject: Mail subject
        channel: Optional channel identifier
    """
    logger.debug(
        f"MAIL_SENT: {mail_id} | {from_agent} → {to_agent} | "
        f"Subject: '{subject}' | Channel: {channel or 'N/A'}"
    )


def trace_mail_received(mail_id: str, by_agent: str) -> None:
    """
    Trace a mail message being received and read.
    
    Args:
        mail_id: Unique message identifier
        by_agent: Agent's email address who received the mail
    """
    logger.debug(f"MAIL_RECEIVED: {mail_id} | By: {by_agent}")