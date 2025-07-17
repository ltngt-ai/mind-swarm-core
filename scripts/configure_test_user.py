#!/usr/bin/env python3
"""
Configure the test user to use ~/mind-swarm-test as their base directory.

This script updates the test user's settings to use a custom base directory
instead of the default pattern.
"""

import sys
from pathlib import Path

# Add the src directory to Python path so we can import mind_swarm modules
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from mind_swarm.auth import AuthService  # noqa: E402
from mind_swarm.utils.user_directories import set_user_base_directory  # noqa: E402


def configure_test_user() -> bool:
    """Configure the test user to use ~/mind-swarm-test as base directory."""
    auth_service = AuthService()

    # Find the test user (test@example.com)
    test_user = auth_service.user_storage.get_user_by_username("test@example.com")

    if not test_user:
        print("❌ Test user (test@example.com) not found!")
        print("Please create the test user first using the auth system.")
        return False

    print(f"📋 Found test user: {test_user.username} (ID: {test_user.user_id})")

    # Check current base directory setting
    current_base = test_user.settings.get("base_directory")
    if current_base:
        print(f"📁 Current base directory: {current_base}")
    else:
        print("📁 No custom base directory set (using default pattern)")

    # Set the custom base directory
    set_user_base_directory(test_user, "~/mind-swarm-test")

    # Update the updated_at field
    from datetime import datetime, timezone

    test_user.updated_at = datetime.now(timezone.utc)

    # Save the updated user
    success = auth_service.user_storage.update_user(test_user)

    if success:
        print("✅ Successfully configured test user base directory to ~/mind-swarm-test")
        print("📂 User subspaces will be created in: ~/mind-swarm-test/subspaces/")
        return True
    else:
        print("❌ Failed to update test user settings")
        return False


if __name__ == "__main__":
    configure_test_user()
