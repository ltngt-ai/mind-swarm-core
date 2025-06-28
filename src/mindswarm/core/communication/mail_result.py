"""
Mail operation result types for error handling without exceptions.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional, Union


class MailErrorType(Enum):
    """Types of mail errors."""

    INVALID_FORMAT = "invalid_format"
    RECIPIENT_NOT_FOUND = "recipient_not_found"
    SENDER_NOT_FOUND = "sender_not_found"
    MAILBOX_FULL = "mailbox_full"
    SYSTEM_ERROR = "system_error"


@dataclass
class MailError:
    """Error result from mail operations."""

    error_type: MailErrorType
    message: str
    details: Optional[dict[str, Any]] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        result = {
            "error": {"type": self.error_type.value, "message": self.message},
            "status": "failed",
        }
        if self.details:
            result["error"]["details"] = self.details
        return result


@dataclass
class MailSuccess:
    """Success result from mail operations."""

    message_id: str
    details: Optional[dict[str, Any]] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        result = {"message_id": self.message_id, "status": "sent"}
        if self.details:
            result.update(self.details)
        return result


# Type alias for mail operation results
MailResult = Union[MailSuccess, MailError]
