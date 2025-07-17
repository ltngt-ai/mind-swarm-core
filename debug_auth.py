#!/usr/bin/env python3
"""
Debug authentication issue.
"""

import sys
from pathlib import Path

# Add the src directory to Python path so we can import mind_swarm modules
sys.path.insert(0, str(Path(__file__).parent / "src"))

from mind_swarm.auth import AuthService  # noqa: E402
from mind_swarm.auth.password import PasswordManager  # noqa: E402


def debug_auth() -> None:
    """Debug authentication issues."""
    print("🔍 Debugging authentication...")

    auth_service = AuthService()

    # Get the test user
    user = auth_service.user_storage.get_user_by_username("test@example.com")
    if not user:
        print("❌ Test user not found")
        return

    print(f"✅ Found user: {user.username}")
    print(f"📧 System email: {user.system_email}")
    print(f"🔒 Security level: {user.security_level}")
    print(f"🟢 Active: {user.is_active}")
    print(f"🔑 Password hash: {user.password_hash[:50]}...")

    # Test password verification directly
    password_manager = PasswordManager()
    test_password = "TestPass123!"

    print(f"\n🧪 Testing password: {test_password}")
    is_valid = password_manager.verify_password(test_password, user.password_hash)
    print(f"✅ Password verification: {is_valid}")

    # Try to create a new password hash and compare
    new_hash = password_manager.hash_password(test_password)
    print(f"🔑 New hash: {new_hash[:50]}...")

    # Test with the new hash
    is_valid_new = password_manager.verify_password(test_password, new_hash)
    print(f"✅ New password verification: {is_valid_new}")

    # Try to login with detailed error info
    print("\n🔐 Attempting login...")
    success, session, message = auth_service.login("test@example.com", test_password)
    print(f"Login result: success={success}, message={message}")

    if not success:
        print("❌ Login failed, let's update the password hash...")
        user.password_hash = new_hash
        update_success = auth_service.user_storage.update_user(user)
        print(f"✅ Password hash updated: {update_success}")

        # Try login again
        print("🔐 Attempting login again...")
        success, session, message = auth_service.login(
            "test@example.com", test_password
        )
        print(f"Login result: success={success}, message={message}")


if __name__ == "__main__":
    debug_auth()
