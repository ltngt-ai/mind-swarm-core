"""
Mail operation result types for error handling without exceptions.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any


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
    details: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        result: dict[str, Any] = {
            "error": {"type": self.error_type.value, "message": self.message},
            "status": "failed",
        }
        if self.details:
            error_dict = result["error"]
            assert isinstance(error_dict, dict)
            error_dict["details"] = self.details
        return result


@dataclass
class MailSuccess:
    """Success result from mail operations."""

    message_id: str
    details: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        result = {"message_id": self.message_id, "status": "sent"}
        if self.details:
            result.update(self.details)
        return result


# Type alias for mail operation results
MailResult = MailSuccess | MailError
