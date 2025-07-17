#!/usr/bin/env python3
"""
Comprehensive authentication demonstration for Mind-Swarm.

This script shows how to:
1. Create users
2. Authenticate users
3. Validate tokens
4. Use authentication in your code

Run with: MIND_SWARM_JWT_SECRET="your-secret-key" python3 auth_demo.py
"""

import os
import sys
from pathlib import Path
from typing import Any

# Add the src directory to Python path so we can import mind_swarm modules
sys.path.insert(0, str(Path(__file__).parent / "src"))

from mind_swarm.auth import AuthService, SecurityLevel  # noqa: E402
from mind_swarm.auth.password import PasswordManager  # noqa: E402


def demonstrate_user_creation() -> Any:
    """Demonstrate user creation and management."""
    print("🔵 USER CREATION DEMONSTRATION")
    print("=" * 50)

    auth_service = AuthService()

    # Create a test user
    username = "demo@example.com"
    password = "DemoPass123!"

    print(f"Creating user: {username}")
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
            print(f"⏰ Created: {user.created_at}")
            return user
    else:
        print(f"❌ {message}")
        # If user already exists, get it
        user = auth_service.user_storage.get_user_by_username(username)
        if user:
            print(f"📋 Found existing user: {user.username}")
            return user

    return None


def demonstrate_login_flow(user: Any) -> Any:
    """Demonstrate the login flow."""
    print("\n🔵 LOGIN FLOW DEMONSTRATION")
    print("=" * 50)

    auth_service = AuthService()

    # Test login with correct credentials
    print("🔐 Testing login with correct credentials...")
    success, session, message = auth_service.login(
        username=user.username, password="DemoPass123!"
    )

    if success and session:
        print(f"✅ Login successful: {message}")
        print(
            f"🎫 Auth token: {session.auth_token[:30] if session.auth_token else 'None'}..."
        )
        print(
            f"🔄 Refresh token: {session.refresh_token[:30] if session.refresh_token else 'None'}..."
        )
        print(f"📧 System email: {session.system_email}")
        print(f"🔒 Security level: {session.security_level}")
        print(f"⏰ Expires: {session.expires_at}")

        # Test with wrong password
        print("\n🔐 Testing login with wrong password...")
        success2, session2, message2 = auth_service.login(
            username=user.username, password="WrongPassword123!"
        )

        if not success2:
            print(f"❌ Login failed as expected: {message2}")

        return session
    else:
        print(f"❌ Login failed: {message}")
        return None


def demonstrate_token_validation(session: Any) -> None:
    """Demonstrate token validation."""
    print("\n🔵 TOKEN VALIDATION DEMONSTRATION")
    print("=" * 50)

    auth_service = AuthService()

    # Validate the access token
    print("🔍 Validating access token...")
    is_valid, user_info = auth_service.validate_token(session.auth_token)

    if is_valid and user_info:
        print("✅ Token is valid!")
        print(f"🆔 User ID: {user_info['user_id']}")
        print(f"👤 Username: {user_info['username']}")
        print(f"🔒 Security level: {user_info['security_level']}")
    else:
        print("❌ Token is invalid!")

    # Test token refresh
    print("\n🔄 Testing token refresh...")
    if session.refresh_token:
        success, new_access_token, new_refresh_token = auth_service.refresh_token(
            session.refresh_token
        )

        if success:
            print("✅ Token refresh successful!")
            print(
                f"🎫 New access token: {new_access_token[:30] if new_access_token else 'None'}..."
            )

            # Validate the new token
            if new_access_token:
                is_valid, user_info = auth_service.validate_token(new_access_token)
            if is_valid:
                print("✅ New token is valid!")
        else:
            print("❌ Token refresh failed!")


def demonstrate_password_security() -> None:
    """Demonstrate password security features."""
    print("\n🔵 PASSWORD SECURITY DEMONSTRATION")
    print("=" * 50)

    password_manager = PasswordManager()

    # Test password validation
    print("🔍 Testing password validation...")

    weak_passwords = [
        "123456",  # Too short, no complexity
        "password",  # Too simple
        "Password123",  # Missing special character
        "password123!",  # Missing uppercase
        "PASSWORD123!",  # Missing lowercase
        "Password!",  # Missing number
    ]

    for password in weak_passwords:
        is_valid, message = password_manager.validate_password_strength(password)
        status = "✅" if is_valid else "❌"
        print(f"{status} '{password}': {message}")

    # Test strong password
    strong_password = "StrongPass123!"
    is_valid, message = password_manager.validate_password_strength(strong_password)
    status = "✅" if is_valid else "❌"
    print(f"{status} '{strong_password}': {message or 'Valid password'}")

    # Generate secure password
    print("\n🔐 Generating secure password...")
    secure_password = password_manager.generate_secure_password(16)
    print(f"Generated password: {secure_password}")

    # Test password hashing
    print("\n🔒 Testing password hashing...")
    original_password = "TestHashingPassword123!"
    hash1 = password_manager.hash_password(original_password)
    hash2 = password_manager.hash_password(original_password)

    print(f"Original: {original_password}")
    print(f"Hash 1: {hash1[:50]}...")
    print(f"Hash 2: {hash2[:50]}...")
    print(f"Hashes are different: {hash1 != hash2}")

    # Test verification
    print(
        f"Hash 1 verifies: {password_manager.verify_password(original_password, hash1)}"
    )
    print(
        f"Hash 2 verifies: {password_manager.verify_password(original_password, hash2)}"
    )
    print(f"Wrong password fails: {password_manager.verify_password('wrong', hash1)}")


def demonstrate_api_usage() -> None:
    """Demonstrate how to use authentication in API endpoints."""
    print("\n🔵 API USAGE DEMONSTRATION")
    print("=" * 50)

    print("Here's how to use authentication in your FastAPI endpoints:")
    print()

    api_code = """
from fastapi import FastAPI, Depends, HTTPException
from mind_swarm.auth import AuthService
from mind_swarm.server.auth_routes import get_current_user
from mind_swarm.schemas.user_session import UserSession

app = FastAPI()

# Public endpoint - no authentication required
@app.get("/api/public")
async def public_endpoint():
    return {"message": "This is a public endpoint"}

# Protected endpoint - requires authentication
@app.get("/api/protected")
async def protected_endpoint(current_user: UserSession = Depends(get_current_user)):
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    return {
        "message": "This is a protected endpoint",
        "user": {
            "user_id": current_user.user_id,
            "username": current_user.username,
            "system_email": current_user.system_email,
            "security_level": current_user.security_level.name
        }
    }

# Admin-only endpoint - requires admin permissions
@app.get("/api/admin")
async def admin_endpoint(current_user: UserSession = Depends(get_current_user)):
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    if current_user.security_level != SecurityLevel.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    return {"message": "This is an admin-only endpoint"}
"""

    print(api_code)

    print(
        "\nTo authenticate requests, include the JWT token in the Authorization header:"
    )
    print("Authorization: Bearer <your-jwt-token>")
    print()
    print("Or as a query parameter:")
    print("GET /api/protected?token=<your-jwt-token>")


def main() -> None:
    """Main demonstration function."""
    print("🚀 Mind-Swarm Authentication System Demonstration")
    print("=" * 60)

    # Check if JWT secret is set
    if not os.environ.get("MIND_SWARM_JWT_SECRET"):
        print("❌ MIND_SWARM_JWT_SECRET environment variable not set!")
        print("Run with: MIND_SWARM_JWT_SECRET='your-secret-key' python3 auth_demo.py")
        return

    try:
        # 1. User creation
        user = demonstrate_user_creation()
        if not user:
            print("❌ Failed to create/get user")
            return

        # 2. Login flow
        session = demonstrate_login_flow(user)
        if not session:
            print("❌ Failed to login")
            return

        # 3. Token validation
        demonstrate_token_validation(session)

        # 4. Password security
        demonstrate_password_security()

        # 5. API usage examples
        demonstrate_api_usage()

        print("\n🎉 Demonstration completed successfully!")
        print("\n📝 Test credentials:")
        print("   Username: demo@example.com")
        print("   Password: DemoPass123!")
        print("   Test User: test@example.com")
        print("   Test Password: TestPass123!")

    except Exception as e:
        print(f"❌ Error during demonstration: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
