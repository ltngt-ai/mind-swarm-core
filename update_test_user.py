#!/usr/bin/env python3
"""Update the test user with the correct details."""

import os
import sqlite3
from datetime import datetime, timezone

import bcrypt

# Set JWT secret
os.environ["MIND_SWARM_JWT_SECRET"] = "dev_secret_key_change_in_production_fixed"


def update_test_user():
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
    print(f"Password: {password}")


if __name__ == "__main__":
    update_test_user()
