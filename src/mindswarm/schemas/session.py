"""
Session schema for user sessions.

Provides a lightweight session model for tracking
user authentication and context.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from uuid import uuid4

from .base import BaseSchema


@dataclass
class Session(BaseSchema):
    """Lightweight session model for user authentication and context."""
    
    # Core identification
    session_id: str = field(default_factory=lambda: str(uuid4()))
    user_id: str = ""
    username: str = ""
    
    # Authentication
    auth_token: Optional[str] = None
    expires_at: Optional[datetime] = None
    
    # Context
    current_project_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Timestamps
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_activity: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert session to dictionary."""
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "username": self.username,
            "auth_token": self.auth_token,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "current_project_id": self.current_project_id,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "last_activity": self.last_activity.isoformat(),
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Session":
        """Create session from dictionary."""
        # Handle datetime conversion
        if data.get("expires_at"):
            data["expires_at"] = datetime.fromisoformat(data["expires_at"])
        if data.get("created_at"):
            data["created_at"] = datetime.fromisoformat(data["created_at"])
        else:
            data["created_at"] = datetime.now(timezone.utc)
        if data.get("last_activity"):
            data["last_activity"] = datetime.fromisoformat(data["last_activity"])
        else:
            data["last_activity"] = datetime.now(timezone.utc)
            
        return cls(**data)
    
    def is_valid(self) -> bool:
        """Check if session is still valid."""
        if not self.auth_token:
            return False
        if self.expires_at and datetime.now(timezone.utc) > self.expires_at:
            return False
        return True
    
    def update_activity(self) -> None:
        """Update last activity timestamp."""
        self.last_activity = datetime.now(timezone.utc)