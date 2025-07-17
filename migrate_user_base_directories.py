#!/usr/bin/env python3
"""Migrate existing users to have base_directory settings."""

import json
import sqlite3
from datetime import datetime, timezone


def migrate_users() -> None:
    """Add base_directory to users who don't have it."""

    conn = sqlite3.connect("data/users.db")
    cursor = conn.cursor()

    # Get all users
    cursor.execute("SELECT user_id, username, settings FROM users")
    users = cursor.fetchall()

    updated_count = 0

    for user_id, username, settings_json in users:
        settings = json.loads(settings_json)

        # Check if user already has base_directory
        if "base_directory" not in settings:
            print(f"Adding base_directory for user: {username}")

            # Extract username part for directory name (remove domain if email)
            username_part = username.split("@")[0] if "@" in username else username
            safe_username = username_part.replace(".", "-").replace(" ", "-").lower()
            settings["base_directory"] = f"~/mind-swarm-{safe_username}"

            # Update user
            now = datetime.now(timezone.utc).isoformat()
            cursor.execute(
                """
                UPDATE users
                SET settings = ?, updated_at = ?
                WHERE user_id = ?
            """,
                (json.dumps(settings), now, user_id),
            )

            updated_count += 1
        else:
            print(
                f"User {username} already has base_directory: {settings['base_directory']}"
            )

    conn.commit()
    conn.close()

    print(f"Migration complete. Updated {updated_count} users.")


if __name__ == "__main__":
    migrate_users()
