#!/usr/bin/env python3
"""Update the test user with the correct details."""

import os
import sqlite3
from datetime import datetime, timezone

import bcrypt

# Load JWT secret from environment - must be set before running
jwt_secret = os.getenv("MIND_SWARM_JWT_SECRET")
if not jwt_secret:
    raise OSError("MIND_SWARM_JWT_SECRET environment variable must be set")


def update_test_user() -> None:
    """Update the test user with correct details."""

    # User details
    new_user_id = "ea7c88b1-59b1-433b-ae30-0e63d8a762b3"
    username = "test@example.com"
    password = "TestPassword123!"

    # Hash the password
    hashed_password = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode(
        "utf-8"
    )

    # Create system email in the right format
    system_email = f"user-{new_user_id[:8]}@external.local.mind_swarm.ai"

    # Connect to database
    conn = sqlite3.connect("data/users.db")
    cursor = conn.cursor()

    # Update user
    now = datetime.now(timezone.utc).isoformat()
    cursor.execute(
        """
        UPDATE users
        SET user_id = ?, password_hash = ?, system_email = ?,
            updated_at = ?, settings = ?
        WHERE username = ?
    """,
        (
            new_user_id,
            hashed_password,
            system_email,
            now,
            '{"base_directory": "~/mind-swarm-test"}',
            username,
        ),
    )

    if cursor.rowcount == 0:
        print(f"User {username} not found")
        conn.close()
        return

    conn.commit()
    conn.close()

    print(f"Updated user: {username}")
    print(f"New User ID: {new_user_id}")
    print(f"New System email: {system_email}")
    print(
        f"Password hash: {hashed_password[:20]}..."
    )  # Only show first 20 chars of hash


if __name__ == "__main__":
    update_test_user()
