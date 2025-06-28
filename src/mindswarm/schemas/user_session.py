"""Session schemas for MindSwarm UI and authentication integration."""

from dataclasses import dataclass, field
from datetime import datetime, timezone

from typing import Optional

from uuid import uuid4

from mindswarm.auth.models import SecurityLevel


@dataclass
class UserSession:
    """User session model that bridges authentication and UI state."""

    # Core identification
    session_id: str = field(default_factory=lambda: str(uuid4()))
    user_id: str = ""
    username: str = ""

    # Authentication context
    auth_token: str | None = None
    refresh_token: str | None = None
    security_level: SecurityLevel = SecurityLevel.USER
    expires_at: datetime | None = None
    roles: list[str] = field(default_factory=list)

    # UI context
    current_project_id: str | None = None
    current_workspace_id: str | None = None
    preferences: dict = field(default_factory=dict)
    custom_aliases: dict[str, str] = field(default_factory=dict)

    # Activity tracking
    last_activity: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Connection info
    websocket_connection_id: str | None = None
    ui_agent_id: str | None = None

    def to_dict(self) -> dict:
        """Convert session to dictionary for storage."""
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "username": self.username,
            "auth_token": self.auth_token,
            "refresh_token": self.refresh_token,
            "security_level": self.security_level.value,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "roles": self.roles,
            "current_project_id": self.current_project_id,
            "current_workspace_id": self.current_workspace_id,
            "preferences": self.preferences,
            "custom_aliases": self.custom_aliases,
            "last_activity": self.last_activity.isoformat(),
            "created_at": self.created_at.isoformat(),
            "websocket_connection_id": self.websocket_connection_id,
            "ui_agent_id": self.ui_agent_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "UserSession":
        """Create session from dictionary."""
        return cls(
            session_id=data.get("session_id", str(uuid4())),
            user_id=data.get("user_id", ""),
            username=data.get("username", ""),
            auth_token=data.get("auth_token"),
            refresh_token=data.get("refresh_token"),
            security_level=SecurityLevel(
                data.get("security_level", SecurityLevel.USER.value)
            ),
            expires_at=(
                datetime.fromisoformat(data["expires_at"])
                if data.get("expires_at")
                else None
            ),
            roles=data.get("roles", []),
            current_project_id=data.get("current_project_id"),
            current_workspace_id=data.get("current_workspace_id"),
            preferences=data.get("preferences", {}),
            custom_aliases=data.get("custom_aliases", {}),
            last_activity=datetime.fromisoformat(
                data.get("last_activity", datetime.now(timezone.utc).isoformat())
            ),
            created_at=datetime.fromisoformat(
                data.get("created_at", datetime.now(timezone.utc).isoformat())
            ),
            websocket_connection_id=data.get("websocket_connection_id"),
            ui_agent_id=data.get("ui_agent_id"),
        )

    def is_authenticated(self) -> bool:
        """Check if session is authenticated."""
        if not self.auth_token:
            return False
        if self.expires_at and datetime.now(timezone.utc) > self.expires_at:
            return False
        return True

    def update_activity(self):
        """Update last activity timestamp."""
        self.last_activity = datetime.now(timezone.utc)
