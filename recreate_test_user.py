#!/usr/bin/env python3
"""
Recreate the test user with proper password.
"""

import sys
from pathlib import Path

# Add the src directory to Python path so we can import mind_swarm modules
sys.path.insert(0, str(Path(__file__).parent / "src"))

from mind_swarm.auth import AuthService, SecurityLevel  # noqa: E402


def recreate_test_user() -> bool:
    """Recreate the test user with proper password."""
    print("🔄 Recreating test user...")

    auth_service = AuthService()

    # Delete existing user if it exists
    existing_user = auth_service.user_storage.get_user_by_username("test@example.com")
    if existing_user:
        print(f"🗑️  Deleting existing user: {existing_user.username}")
        success = auth_service.user_storage.delete_user(existing_user.user_id)
        print(f"✅ User deleted: {success}")

    # Create new user
    username = "test@example.com"
    password = "TestPass123!"

    print(f"👤 Creating new user: {username}")
    success, message = auth_service.register_user(
        username=username, password=password, security_level=SecurityLevel.USER
    )

    if success:
        print(f"✅ {message}")

        # Get the created user
        user = auth_service.user_storage.get_user_by_username(username)
        if user:
            print(f"📧 System email: {user.system_email}")
            print(f"🔒 Security level: {user.security_level}")
            print(f"🆔 User ID: {user.user_id}")
            print(f"🟢 Active: {user.is_active}")

        # Test login
        print("\n🔐 Testing login...")
        success, session, message = auth_service.login(username, password)
        if success and session:
            print(f"✅ Login successful: {message}")
            print(f"🎫 Auth token: {session.auth_token[:20]}...")
            print(f"📧 System email: {session.system_email}")
            print(f"🔒 Security level: {session.security_level}")
            return True
        else:
            print(f"❌ Login failed: {message}")
            return False
    else:
        print(f"❌ Failed to create user: {message}")
        return False


if __name__ == "__main__":
    print("=" * 60)
    print("    Mind-Swarm Test User Recreation")
    print("=" * 60)

    if recreate_test_user():
        print("\n🎉 Test user recreated successfully!")
        print("\n📝 Use these credentials:")
        print("   Username: test@example.com")
        print("   Password: TestPass123!")
    else:
        print("\n❌ Failed to recreate test user")
        sys.exit(1)

    print("\n" + "=" * 60)
