#!/usr/bin/env python3
"""Create a test user for testing purposes."""

import os
import sqlite3
from datetime import datetime, timezone

import bcrypt

# Set JWT secret
os.environ["MIND_SWARM_JWT_SECRET"] = "dev_secret_key_change_in_production_fixed"


def create_test_user() -> None:
    """Create the test user directly in the database."""

    # User details
    user_id = "ea7c88b1-59b1-433b-ae30-0e63d8a762b3"
    username = "test@example.com"
    password = "TestPassword123!"

    # Hash the password
    hashed_password = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode(
        "utf-8"
    )

    # Create system email
    system_email = f"user-{user_id[:8]}@system.local.mind-swarm.ai"

    # Connect to database
    conn = sqlite3.connect("data/users.db")
    cursor = conn.cursor()

    # Create users table if it doesn't exist
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            hashed_password TEXT NOT NULL,
            system_email TEXT UNIQUE NOT NULL,
            security_level INTEGER NOT NULL DEFAULT 4,
            is_active BOOLEAN NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            settings TEXT DEFAULT '{}'
        )
    """
    )

    # Check if user already exists
    cursor.execute("SELECT user_id FROM users WHERE username = ?", (username,))
    if cursor.fetchone():
        print(f"User {username} already exists")
        conn.close()
        return

    # Insert user
    now = datetime.now(timezone.utc).isoformat()
    cursor.execute(
        """
        INSERT INTO users (
            user_id, username, hashed_password, system_email,
            security_level, is_active, created_at, updated_at, settings
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
        (
            user_id,
            username,
            hashed_password,
            system_email,
            4,
            True,
            now,
            now,
            '{"base_directory": "~/mind-swarm-test"}',
        ),
    )

    conn.commit()
    conn.close()

    print(f"Created user: {username}")
    print(f"User ID: {user_id}")
    print(f"System email: {system_email}")
    print(f"Password: {password}")


if __name__ == "__main__":
    create_test_user()
