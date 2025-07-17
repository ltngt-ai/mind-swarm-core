"""
Session Storage Service for UI Agent

This service handles persistence of user sessions across server restarts.
It's designed with future auth integration in mind.
"""

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class StoredSession:
    """Session data that gets persisted to storage."""

    user_id: str
    username: str  # User's username (often looks like email)
    current_project_id: str | None
    current_workspace_id: str | None
    last_activity: str  # ISO format timestamp
    preferences: str  # JSON string
    custom_aliases: str  # JSON string
    # Auth fields
    auth_token: str | None = None
    refresh_token: str | None = None
    expires_at: str | None = None
    roles: str | None = None  # JSON array

    @classmethod
    def from_user_session(cls, session: Any) -> "StoredSession":
        """Convert UserSession to StoredSession for persistence."""
        return cls(
            user_id=session.user_id,
            username=session.username,
            current_project_id=session.current_project_id,
            current_workspace_id=session.current_workspace_id,
            last_activity=session.last_activity.isoformat(),
            preferences=json.dumps(session.preferences),
            custom_aliases=json.dumps(session.custom_aliases),
            auth_token=session.auth_token,
            refresh_token=session.refresh_token,
            expires_at=session.expires_at.isoformat() if session.expires_at else None,
            roles=json.dumps(session.roles),
        )

    def to_user_session(self) -> Any:
        """Convert StoredSession back to UserSession."""
        # Import here to avoid circular dependency
        from mind_swarm.auth.models import SecurityLevel
        from mind_swarm.schemas.session import Session

        session = Session(
            user_id=self.user_id,
            username=self.username,
            current_subspace_id=self.current_project_id,
            last_activity=datetime.fromisoformat(
                self.last_activity.replace("Z", "+00:00")
            ),
            auth_token=self.auth_token,
            expires_at=(
                datetime.fromisoformat(self.expires_at) if self.expires_at else None
            ),
        )
        # Store additional fields in metadata
        session.metadata.update(
            {
                "current_workspace_id": self.current_workspace_id,
                "preferences": json.loads(self.preferences),
                "custom_aliases": json.loads(self.custom_aliases),
                "refresh_token": self.refresh_token,
                "roles": json.loads(self.roles) if self.roles else [],
                "security_level": SecurityLevel.USER.value,  # Default level
            }
        )
        return session


class SessionStorage:
    """
    Handles persistence of UI Agent sessions.

    Uses SQLite for storage with a schema designed to support
    future authentication features.
    """

    def __init__(self, db_path: Path | None = None):
        """
        Initialize session storage.

        Args:
            db_path: Path to SQLite database. Defaults to data/sessions.db
        """
        if db_path is None:
            # Use default path in data directory
            db_path = Path("data/sessions.db")

        # Ensure the path is a Path object
        self.db_path = Path(db_path)

        # Create parent directory if it doesn't exist
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._init_database()

    def _init_database(self) -> None:
        """Initialize the database schema."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_sessions (
                    user_id TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    current_project_id TEXT,
                    current_workspace_id TEXT,
                    last_activity TEXT NOT NULL,
                    preferences TEXT NOT NULL DEFAULT '{}',
                    custom_aliases TEXT NOT NULL DEFAULT '{}',
                    -- Auth fields
                    auth_token TEXT,
                    refresh_token TEXT,
                    expires_at TEXT,
                    roles TEXT DEFAULT '[]',
                    -- Metadata
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """
            )

            # Create index for auth token lookups (future use)
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_auth_token
                ON user_sessions(auth_token)
                WHERE auth_token IS NOT NULL
            """
            )

            # Create index for session expiry (future use)
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_expires_at
                ON user_sessions(expires_at)
                WHERE expires_at IS NOT NULL
            """
            )

            conn.commit()

            # Migrate existing sessions to add email field if needed
            self._migrate_schema(conn)

        logger.info(f"Session storage initialized at {self.db_path}")

    def _migrate_schema(self, conn: Any) -> None:
        """Migrate database schema to add email field if it doesn't exist."""
        try:
            # Check if we need to migrate from email to username
            cursor = conn.execute("PRAGMA table_info(user_sessions)")
            columns = [row[1] for row in cursor.fetchall()]

            if "email" in columns and "username" not in columns:
                logger.info("Migrating session storage schema from email to username")

                # Add username column
                conn.execute(
                    """
                    ALTER TABLE user_sessions
                    ADD COLUMN username TEXT NOT NULL DEFAULT ''
                """
                )

                # Copy email values to username
                conn.execute(
                    """
                    UPDATE user_sessions
                    SET username = email
                """
                )

                # Drop email column (SQLite doesn't support DROP COLUMN directly)
                # Would need to recreate table, but leaving for now

                conn.commit()
                logger.info("Session storage schema migration completed")
        except Exception as e:
            logger.warning(f"Schema migration check failed: {e}")

    def save_session(self, session: Any) -> bool:
        """
        Save or update a user session.

        Args:
            session: UserSession object to persist

        Returns:
            True if successful, False otherwise
        """
        try:
            stored = StoredSession.from_user_session(session)

            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO user_sessions (
                        user_id, username, current_project_id, current_workspace_id,
                        last_activity, preferences, custom_aliases,
                        auth_token, refresh_token, expires_at, roles,
                        updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                    (
                        stored.user_id,
                        stored.username,
                        stored.current_project_id,
                        stored.current_workspace_id,
                        stored.last_activity,
                        stored.preferences,
                        stored.custom_aliases,
                        stored.auth_token,
                        stored.refresh_token,
                        stored.expires_at,
                        stored.roles,
                    ),
                )
                conn.commit()

            logger.debug(f"Saved session for user: {session.user_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to save session for {session.user_id}: {e}")
            return False

    def load_session(self, user_id: str) -> Any:
        """
        Load a user session from storage.

        Args:
            user_id: User ID to load session for

        Returns:
            UserSession object or None if not found
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    """
                    SELECT * FROM user_sessions WHERE user_id = ?
                """,
                    (user_id,),
                )
                row = cursor.fetchone()

            if not row:
                return None

            # Convert row to StoredSession
            stored = StoredSession(
                user_id=row["user_id"],
                username=(
                    row["username"]
                    if "username" in row.keys()
                    else (row["email"] if "email" in row.keys() else "")
                ),
                current_project_id=row["current_project_id"],
                current_workspace_id=row["current_workspace_id"],
                last_activity=row["last_activity"],
                preferences=row["preferences"],
                custom_aliases=row["custom_aliases"],
                auth_token=row["auth_token"],
                refresh_token=row["refresh_token"],
                expires_at=row["expires_at"],
                roles=row["roles"],
            )

            # Convert to UserSession
            session = stored.to_user_session()
            logger.debug(f"Loaded session for user: {user_id}")
            return session

        except Exception as e:
            logger.error(f"Failed to load session for {user_id}: {e}")
            return None

    def load_session_by_token(self, auth_token: str) -> Any:
        """
        Load a user session by auth token.

        Args:
            auth_token: Authentication token

        Returns:
            UserSession object or None if not found
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    """
                    SELECT * FROM user_sessions WHERE auth_token = ?
                """,
                    (auth_token,),
                )
                row = cursor.fetchone()

            if not row:
                return None

            # Convert row to StoredSession
            stored = StoredSession(
                user_id=row["user_id"],
                username=(
                    row["username"]
                    if "username" in row.keys()
                    else (row["email"] if "email" in row.keys() else "")
                ),
                current_project_id=row["current_project_id"],
                current_workspace_id=row["current_workspace_id"],
                last_activity=row["last_activity"],
                preferences=row["preferences"],
                custom_aliases=row["custom_aliases"],
                auth_token=row["auth_token"],
                refresh_token=row["refresh_token"],
                expires_at=row["expires_at"],
                roles=row["roles"],
            )

            # Convert to UserSession
            session = stored.to_user_session()

            # Check if session is expired
            if session.expires_at and datetime.utcnow() > session.expires_at:
                logger.debug(f"Session expired for token: {auth_token[:8]}...")
                return None

            logger.debug(f"Loaded session by token for user: {session.user_id}")
            return session

        except Exception as e:
            logger.error(f"Failed to load session by token: {e}")
            return None

    def delete_session(self, user_id: str) -> bool:
        """
        Delete a user session.

        Args:
            user_id: User ID to delete session for

        Returns:
            True if successful, False otherwise
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("DELETE FROM user_sessions WHERE user_id = ?", (user_id,))
                conn.commit()

            logger.debug(f"Deleted session for user: {user_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to delete session for {user_id}: {e}")
            return False

    def clear_all_sessions(self) -> int:
        """
        Clear all sessions from storage.

        Returns:
            Number of sessions deleted
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute("SELECT COUNT(*) FROM user_sessions")
                result = cursor.fetchone()
                count = int(result[0]) if result else 0

                conn.execute("DELETE FROM user_sessions")
                conn.commit()

                logger.info(f"Cleared {count} sessions from database")
                return count
        except Exception as e:
            logger.error(f"Failed to clear sessions: {e}")
            return 0

    def load_all_sessions(self) -> dict[str, Any]:
        """
        Load all sessions from storage.

        Returns:
            Dict mapping user_id to UserSession objects
        """
        sessions = {}

        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                # TODO: Implement pagination/lazy loading when user base grows large
                # For now, loading all sessions is fine for expected user counts
                cursor = conn.execute("SELECT * FROM user_sessions")
                rows = cursor.fetchall()

            for row in rows:
                stored = StoredSession(
                    user_id=row["user_id"],
                    username=(
                        row["username"]
                        if "username" in row.keys()
                        else (row["email"] if "email" in row.keys() else "")
                    ),
                    current_project_id=row["current_project_id"],
                    current_workspace_id=row["current_workspace_id"],
                    last_activity=row["last_activity"],
                    preferences=row["preferences"],
                    custom_aliases=row["custom_aliases"],
                    auth_token=row["auth_token"],
                    refresh_token=row["refresh_token"],
                    expires_at=row["expires_at"],
                    roles=row["roles"],
                )

                session = stored.to_user_session()
                sessions[session.user_id] = session

            logger.info(f"Loaded {len(sessions)} sessions from storage")
            return sessions

        except Exception as e:
            logger.error(f"Failed to load sessions: {e}")
            return {}

    def cleanup_expired_sessions(self) -> int:
        """
        Remove expired sessions (for future auth integration).

        Returns:
            Number of sessions removed
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                # For now, just clean up sessions inactive for > 30 days
                # In future, will check expires_at field
                cursor = conn.execute(
                    """
                    DELETE FROM user_sessions
                    WHERE datetime(last_activity) < datetime('now', '-30 days')
                """
                )
                removed = cursor.rowcount
                conn.commit()

            if removed > 0:
                logger.info(f"Cleaned up {removed} expired sessions")
            return removed

        except Exception as e:
            logger.error(f"Failed to cleanup expired sessions: {e}")
            return 0

    def get_session_stats(self) -> dict[str, Any]:
        """Get statistics about stored sessions."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                # Total sessions
                total = conn.execute("SELECT COUNT(*) FROM user_sessions").fetchone()[0]

                # Active sessions (last 24 hours)
                active = conn.execute(
                    """
                    SELECT COUNT(*) FROM user_sessions
                    WHERE datetime(last_activity) > datetime('now', '-1 day')
                """
                ).fetchone()[0]

                # Sessions with projects
                with_project = conn.execute(
                    """
                    SELECT COUNT(*) FROM user_sessions
                    WHERE current_project_id IS NOT NULL
                """
                ).fetchone()[0]

                # Sessions with custom aliases
                with_aliases = conn.execute(
                    """
                    SELECT COUNT(*) FROM user_sessions
                    WHERE custom_aliases != '{}'
                """
                ).fetchone()[0]

            return {
                "total_sessions": total,
                "active_sessions_24h": active,
                "sessions_with_project": with_project,
                "sessions_with_custom_aliases": with_aliases,
            }

        except Exception as e:
            logger.error(f"Failed to get session stats: {e}")
            return {}
