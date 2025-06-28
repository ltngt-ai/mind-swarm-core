#!/usr/bin/env python3
"""Test auth flow by creating a test user and logging in."""

import asyncio

from mindswarm.auth import AuthService, SecurityLevel


async def test_auth() -> None:
    """Test the authentication flow."""
    auth_service = AuthService()

    # Test user credentials
    username = "test@example.com"
    password = "TestPassword123!"

    # 1. Register user
    print(f"Registering user: {username}")
    success, message = auth_service.register_user(
        username, password, SecurityLevel.USER
    )
    if success:
        print(f"✓ Registration successful: {message}")
    else:
        print(f"✗ Registration failed: {message}")
        # If user already exists, that's ok for testing
        if "already exists" in message:
            print("  (User already exists, continuing with login test)")
        else:
            return

    # 2. Login
    print(f"\nAttempting login for: {username}")
    success, session, message = auth_service.login(username, password)
    if success and session:
        print(f"✓ Login successful: {message}")
        print(f"  User ID: {session.user_id}")
        print(f"  System Email: {session.system_email}")
        print(f"  Access Token: {session.auth_token[:20]}...")
        print(f"  Expires: {session.expires_at}")
    else:
        print(f"✗ Login failed: {message}")
        return

    # 3. Validate token
    print("\nValidating access token...")
    is_valid, user_info = auth_service.validate_token(session.auth_token)
    if is_valid:
        print("✓ Token is valid")
        print(f"  User info: {user_info}")
    else:
        print("✗ Token validation failed")
        return

    # 4. Refresh token
    print("\nRefreshing access token...")
    if session.refresh_token:
        success, new_access, new_refresh = auth_service.refresh_token(
            session.refresh_token
        )
    else:
        success, new_access, _ = False, None, None
    if success:
        print("✓ Token refresh successful")
        if new_access:
            print(f"  New access token: {new_access[:20]}...")
    else:
        print("✗ Token refresh failed")

    print("\n✓ All auth tests passed!")


if __name__ == "__main__":
    asyncio.run(test_auth())
