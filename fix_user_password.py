#!/usr/bin/env python3
"""Fix the test user password to use Argon2 instead of bcrypt."""

import os
import sqlite3
from datetime import datetime, timezone

import argon2

# Set JWT secret
os.environ["MIND_SWARM_JWT_SECRET"] = "dev_secret_key_change_in_production_fixed"


def fix_user_password() -> None:
    """Fix the test user password to use Argon2."""

    username = "test@example.com"
    password = "TestPassword123!"

    # Create Argon2 password hasher
    hasher = argon2.PasswordHasher(
        time_cost=2,  # Number of iterations
        memory_cost=102400,  # Memory usage in KiB (100 MiB)
        parallelism=8,  # Number of parallel threads
        hash_len=32,  # Length of the hash in bytes
        salt_len=16,  # Length of the salt in bytes
    )

    # Hash the password with Argon2
    hashed_password = hasher.hash(password)

    # Connect to database
    conn = sqlite3.connect("data/users.db")
    cursor = conn.cursor()

    # Update user password
    now = datetime.now(timezone.utc).isoformat()
    cursor.execute(
        """
        UPDATE users
        SET password_hash = ?, updated_at = ?
        WHERE username = ?
    """,
        (hashed_password, now, username),
    )

    if cursor.rowcount == 0:
        print(f"User {username} not found")
        conn.close()
        return

    conn.commit()
    conn.close()

    print(f"Updated user {username} password to use Argon2")
    print(f"Password: {password}")
    print(f"Hash: {hashed_password[:50]}...")


if __name__ == "__main__":
    fix_user_password()
