"""
Pydantic schemas for mailbox system.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class MailboxInfoModel(BaseModel):
    """Pydantic model for mailbox information that can be persisted."""

    email_address: str = Field(..., description="Full email address")
    agent_id: str = Field(..., description="Agent identifier")
    project_id: str = Field(..., description="Project/subspace identifier")
    registered_at: datetime = Field(..., description="When the mailbox was registered")
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Additional metadata"
    )

    class Config:
        """Pydantic configuration."""

        json_encoders = {
            datetime: lambda v: v.isoformat(),
        }
