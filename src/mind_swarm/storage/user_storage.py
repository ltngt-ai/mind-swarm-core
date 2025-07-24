"""User storage implementation for Mind-Swarm authentication."""

import json
import sqlite3
from pathlib import Path

from mind_swarm.auth.models import SecurityLevel, User
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class UserStorage:
    """Handles user data persistence in SQLite."""

    def __init__(self, db_path: str | None = None):
        """Initialize user storage.

        Args:
            db_path: Path to SQLite database. If not provided, uses default.
        """
        if db_path is None:
            # Use PathManager for consistent data directory path
            try:
                from mind_swarm.services.path_manager import get_path_manager

                path_manager = get_path_manager()
                data_dir = path_manager.get_storage_path()
                self.db_path = data_dir / "users.db"
            except (ImportError, AttributeError, RuntimeError) as e:
                logger.warning(
                    f"Failed to initialize PathManager for user storage: {e}",
                    exc_info=True,
                )
                # Fallback if PathManager not available
                self.db_path = Path("data/users.db")
        else:
            self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self._init_database()

    def _init_database(self) -> None:
        """Initialize the database schema."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        user_id TEXT PRIMARY KEY,
                        username TEXT UNIQUE NOT NULL,
                        password_hash TEXT NOT NULL,
                        system_email TEXT UNIQUE,
                        security_level INTEGER NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        is_active INTEGER NOT NULL DEFAULT 1,
                        settings TEXT NOT NULL DEFAULT '{}'
                    )
                """
                )

                # Create index on username for faster lookups
                conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_users_username
                    ON users(username)
                """
                )

                conn.commit()
                logger.info(f"User storage initialized at {self.db_path}")
        except Exception as e:
            logger.error(
                f"Failed to initialize user database at {self.db_path}: {e}",
                exc_info=True,
            )
            raise

    def create_user(self, user: User) -> bool:
        """Create a new user in the database.

        Args:
            user: User object to create

        Returns:
            True if created successfully, False otherwise
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO users (
                        user_id, username, password_hash, system_email, security_level,
                        created_at, updated_at, is_active, settings
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    (
                        user.user_id,
                        user.username,
                        user.password_hash,
                        user.system_email,
                        user.security_level.value,
                        user.created_at.isoformat(),
                        user.updated_at.isoformat(),
                        int(user.is_active),
                        json.dumps(user.settings),
                    ),
                )
                conn.commit()
                return True
        except sqlite3.IntegrityError as e:
            logger.warning(f"User already exists with username {user.username}: {e}")
            return False
        except Exception as e:
            logger.error(f"Failed to create user {user.username}: {e}", exc_info=True)
            return False

    def get_user_by_username(self, username: str) -> User | None:
        """Get a user by username.

        Args:
            username: Username to search for

        Returns:
            User object if found, None otherwise
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    """
                    SELECT * FROM users WHERE username = ?
                """,
                    (username,),
                )

                row = cursor.fetchone()
                if row:
                    return User(
                        user_id=row["user_id"],
                        username=row["username"],
                        password_hash=row["password_hash"],
                        system_email=(
                            row["system_email"] if "system_email" in row.keys() else ""
                        ),
                        security_level=SecurityLevel(row["security_level"]),
                        created_at=row["created_at"],
                        updated_at=row["updated_at"],
                        is_active=bool(row["is_active"]),
                        settings=json.loads(row["settings"]),
                    )

                return None
        except Exception as e:
            logger.error(
                f"Failed to get user by username {username}: {e}", exc_info=True
            )
            return None

    def get_user_by_id(self, user_id: str) -> User | None:
        """Get a user by ID.

        Args:
            user_id: User ID to search for

        Returns:
            User object if found, None otherwise
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    """
                    SELECT * FROM users WHERE user_id = ?
                """,
                    (user_id,),
                )

                row = cursor.fetchone()
                if row:
                    return User(
                        user_id=row["user_id"],
                        username=row["username"],
                        password_hash=row["password_hash"],
                        system_email=(
                            row["system_email"] if "system_email" in row.keys() else ""
                        ),
                        security_level=SecurityLevel(row["security_level"]),
                        created_at=row["created_at"],
                        updated_at=row["updated_at"],
                        is_active=bool(row["is_active"]),
                        settings=json.loads(row["settings"]),
                    )

                return None
        except Exception as e:
            logger.error(f"Failed to get user by ID {user_id}: {e}", exc_info=True)
            return None

    def update_user(self, user: User) -> bool:
        """Update an existing user.

        Args:
            user: User object with updated data

        Returns:
            True if updated successfully, False otherwise
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    """
                    UPDATE users SET
                        username = ?,
                        password_hash = ?,
                        system_email = ?,
                        security_level = ?,
                        updated_at = ?,
                        is_active = ?,
                        settings = ?
                    WHERE user_id = ?
                """,
                    (
                        user.username,
                        user.password_hash,
                        user.system_email,
                        user.security_level.value,
                        user.updated_at.isoformat(),
                        int(user.is_active),
                        json.dumps(user.settings),
                        user.user_id,
                    ),
                )
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"Failed to update user {user.user_id}: {e}", exc_info=True)
            return False

    def delete_user(self, user_id: str) -> bool:
        """Delete a user from the database.

        Args:
            user_id: ID of user to delete

        Returns:
            True if deleted successfully, False otherwise
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    """
                    DELETE FROM users WHERE user_id = ?
                """,
                    (user_id,),
                )
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"Failed to delete user {user_id}: {e}", exc_info=True)
            return False

    def list_users(
        self,
        skip: int = 0,
        limit: int = 100,
        security_level: SecurityLevel | None = None,
    ) -> list[User]:
        """List users with optional filtering.

        Args:
            skip: Number of users to skip
            limit: Maximum number of users to return
            security_level: Optional security level filter

        Returns:
            List of User objects
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row

                query = "SELECT * FROM users WHERE 1=1"
                params = []

                if security_level is not None:
                    query += " AND security_level = ?"
                    params.append(security_level.value)

                query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
                params.extend([limit, skip])

                cursor = conn.execute(query, params)

                users = []
                for row in cursor:
                    users.append(
                        User(
                            user_id=row["user_id"],
                            username=row["username"],
                            password_hash=row["password_hash"],
                            system_email=(
                                row["system_email"]
                                if "system_email" in row.keys()
                                else ""
                            ),
                            security_level=SecurityLevel(row["security_level"]),
                            created_at=row["created_at"],
                            updated_at=row["updated_at"],
                            is_active=bool(row["is_active"]),
                            settings=json.loads(row["settings"]),
                        )
                    )

                return users
        except Exception as e:
            logger.error(f"Failed to list users: {e}", exc_info=True)
            return []

    def list_all_users(self) -> list[User]:
        """List all users in the database.

        Returns:
            List of all User objects
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    """
                    SELECT * FROM users WHERE is_active = 1 ORDER BY created_at DESC
                    """
                )

                users = []
                for row in cursor:
                    users.append(
                        User(
                            user_id=row["user_id"],
                            username=row["username"],
                            password_hash=row["password_hash"],
                            system_email=(
                                row["system_email"]
                                if "system_email" in row.keys()
                                else ""
                            ),
                            security_level=SecurityLevel(row["security_level"]),
                            created_at=row["created_at"],
                            updated_at=row["updated_at"],
                            is_active=bool(row["is_active"]),
                            settings=json.loads(row["settings"]),
                        )
                    )

                return users
        except Exception as e:
            logger.error(f"Failed to list all users: {e}", exc_info=True)
            return []

    def update_user_settings(self, user_id: str, settings: dict) -> bool:
        """Update user settings.

        Args:
            user_id: ID of user to update
            settings: New settings dictionary

        Returns:
            True if updated successfully, False otherwise
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    """
                    UPDATE users SET
                        settings = ?,
                        updated_at = datetime('now')
                    WHERE user_id = ?
                """,
                    (json.dumps(settings), user_id),
                )
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            logger.error(
                f"Failed to update user settings for {user_id}: {e}", exc_info=True
            )
            return False

    def user_exists(self, username: str) -> bool:
        """Check if a user exists by username.

        Args:
            username: Username to check

        Returns:
            True if user exists, False otherwise
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    """
                    SELECT COUNT(*) FROM users WHERE username = ?
                """,
                    (username,),
                )

                result = cursor.fetchone()
                count = result[0] if result else 0
                return bool(count > 0)
        except Exception as e:
            logger.error(
                f"Failed to check if user exists with username {username}: {e}",
                exc_info=True,
            )
            return False
