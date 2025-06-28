"""Authentication models for MindSwarm."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import IntEnum

from typing import Optional

from uuid import uuid4


class SecurityLevel(IntEnum):
    """Security levels for users and agents."""

    AGENT = 1  # Normal agent only able to access its project
    PRIVILEGED_AGENT = 2  # Agents that can access other projects
    USER = 4  # Users and external AI over MCP
    ADMIN = 5  # Access to everything (direct server access only)

    def __str__(self) -> str:
        return self.name

    def can_access_level(self, required_level: "SecurityLevel") -> bool:
        """Check if this security level can access a resource requiring another level."""
        return self.value >= required_level.value


@dataclass
class User:
    """User model for authentication."""

    user_id: str = field(default_factory=lambda: str(uuid4()))
    username: str = ""  # Username for login (often looks like email)
    password_hash: str = ""
    system_email: str = ""  # MindSwarm mailbox address (e.g. user-123@external.local.mindswarm.ltngt.ai)
    security_level: SecurityLevel = SecurityLevel.USER
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    is_active: bool = True
    settings: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert user to dictionary for storage."""
        return {
            "user_id": self.user_id,
            "username": self.username,
            "password_hash": self.password_hash,
            "system_email": self.system_email,
            "security_level": self.security_level.value,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "is_active": self.is_active,
            "settings": self.settings,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "User":
        """Create user from dictionary."""
        return cls(
            user_id=data["user_id"],
            username=data.get(
                "username", data.get("email", "")
            ),  # Handle migration from email->username
            password_hash=data["password_hash"],
            system_email=data.get(
                "system_email", ""
            ),  # Handle old users without system_email
            security_level=SecurityLevel(data["security_level"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            updated_at=datetime.fromisoformat(data["updated_at"]),
            is_active=data["is_active"],
            settings=data.get("settings", {}),
        )


@dataclass
class AuthenticatedSession:
    """Authenticated session model."""

    session_id: str = field(default_factory=lambda: str(uuid4()))
    user_id: str = ""
    username: str = ""  # Username (for display/logging)
    system_email: str = ""  # MindSwarm mailbox address for the user
    auth_token: str = ""
    refresh_token: str | None = None
    security_level: SecurityLevel = SecurityLevel.USER
    expires_at: datetime | None = None
    last_activity: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    ip_address: str | None = None
    user_agent: str | None = None

    def to_dict(self) -> dict:
        """Convert session to dictionary for storage."""
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "username": self.username,
            "system_email": self.system_email,
            "auth_token": self.auth_token,
            "refresh_token": self.refresh_token,
            "security_level": self.security_level.value,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "last_activity": self.last_activity.isoformat(),
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AuthenticatedSession":
        """Create session from dictionary."""
        return cls(
            session_id=data["session_id"],
            user_id=data["user_id"],
            username=data.get("username", data.get("email", "")),  # Handle migration
            system_email=data.get(
                "system_email", ""
            ),  # Handle old sessions without system_email
            auth_token=data["auth_token"],
            refresh_token=data.get("refresh_token"),
            security_level=SecurityLevel(data["security_level"]),
            expires_at=(
                datetime.fromisoformat(data["expires_at"])
                if data.get("expires_at")
                else None
            ),
            last_activity=datetime.fromisoformat(data["last_activity"]),
            ip_address=data.get("ip_address"),
            user_agent=data.get("user_agent"),
        )

    def is_expired(self) -> bool:
        """Check if session is expired."""
        if not self.expires_at:
            return False
        return datetime.now(timezone.utc) > self.expires_at
