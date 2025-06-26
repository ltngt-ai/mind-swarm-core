"""
Tests for authentication system.
"""

import os
from datetime import datetime, timedelta, timezone

import pytest

from mindswarm.auth import (
    AuthenticatedSession,
    PasswordManager,
    SecurityLevel,
    TokenManager,
    User,
)


class TestSecurityLevel:
    """Test SecurityLevel enum."""
    
    def test_security_levels(self):
        """Test security level values and ordering."""
        assert SecurityLevel.AGENT < SecurityLevel.PRIVILEGED_AGENT
        assert SecurityLevel.PRIVILEGED_AGENT < SecurityLevel.USER
        assert SecurityLevel.USER < SecurityLevel.ADMIN
    
    def test_can_access_level(self):
        """Test access level checking."""
        # Admin can access everything
        assert SecurityLevel.ADMIN.can_access_level(SecurityLevel.AGENT)
        assert SecurityLevel.ADMIN.can_access_level(SecurityLevel.USER)
        assert SecurityLevel.ADMIN.can_access_level(SecurityLevel.ADMIN)
        
        # User can access user and below
        assert SecurityLevel.USER.can_access_level(SecurityLevel.AGENT)
        assert SecurityLevel.USER.can_access_level(SecurityLevel.USER)
        assert not SecurityLevel.USER.can_access_level(SecurityLevel.ADMIN)
        
        # Agent can only access agent level
        assert SecurityLevel.AGENT.can_access_level(SecurityLevel.AGENT)
        assert not SecurityLevel.AGENT.can_access_level(SecurityLevel.USER)


class TestUser:
    """Test User model."""
    
    def test_user_creation(self):
        """Test creating a user."""
        user = User(
            username="test@example.com",
            password_hash="hashed",
            system_email="user-123@external.local.mindswarm.ltngt.ai"
        )
        
        assert user.username == "test@example.com"
        assert user.password_hash == "hashed"
        assert user.system_email == "user-123@external.local.mindswarm.ltngt.ai"
        assert user.security_level == SecurityLevel.USER
        assert user.is_active is True
    
    def test_user_serialization(self):
        """Test user serialization and deserialization."""
        user = User(
            username="test@example.com",
            password_hash="hashed",
            system_email="user-123@external.local.mindswarm.ltngt.ai",
            security_level=SecurityLevel.ADMIN
        )
        
        # Serialize
        data = user.to_dict()
        assert data["username"] == "test@example.com"
        assert data["security_level"] == SecurityLevel.ADMIN.value
        
        # Deserialize
        user2 = User.from_dict(data)
        assert user2.username == user.username
        assert user2.user_id == user.user_id
        assert user2.security_level == user.security_level


class TestAuthenticatedSession:
    """Test AuthenticatedSession model."""
    
    def test_session_creation(self):
        """Test creating an authenticated session."""
        session = AuthenticatedSession(
            user_id="user-123",
            username="test@example.com",
            system_email="user-123@external.local.mindswarm.ltngt.ai",
            auth_token="token123"
        )
        
        assert session.user_id == "user-123"
        assert session.username == "test@example.com"
        assert session.auth_token == "token123"
        assert session.security_level == SecurityLevel.USER
    
    def test_session_expiry(self):
        """Test session expiry checking."""
        # Non-expiring session
        session = AuthenticatedSession(user_id="user-123")
        assert not session.is_expired()
        
        # Future expiry
        session.expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        assert not session.is_expired()
        
        # Past expiry
        session.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        assert session.is_expired()


class TestPasswordManager:
    """Test PasswordManager."""
    
    def test_password_hashing(self):
        """Test password hashing and verification."""
        pm = PasswordManager()
        
        password = "MySecurePassword123!"
        hash = pm.hash_password(password)
        
        # Hash should be different from password
        assert hash != password
        
        # Should verify correctly
        assert pm.verify_password(password, hash)
        
        # Wrong password should fail
        assert not pm.verify_password("WrongPassword", hash)
    
    def test_password_validation(self):
        """Test password strength validation."""
        pm = PasswordManager()
        
        # Too short
        valid, msg = pm.validate_password_strength("Short1!")
        assert not valid
        assert "8 characters" in msg
        
        # Missing uppercase
        valid, msg = pm.validate_password_strength("lowercase123!")
        assert not valid
        assert "uppercase" in msg
        
        # Missing lowercase
        valid, msg = pm.validate_password_strength("UPPERCASE123!")
        assert not valid
        assert "lowercase" in msg
        
        # Missing number
        valid, msg = pm.validate_password_strength("NoNumbers!")
        assert not valid
        assert "number" in msg
        
        # Missing special
        valid, msg = pm.validate_password_strength("NoSpecial123")
        assert not valid
        assert "special" in msg
        
        # Valid password
        valid, msg = pm.validate_password_strength("ValidPass123!")
        assert valid
        assert msg == ""
    
    def test_password_generation(self):
        """Test secure password generation."""
        pm = PasswordManager()
        
        # Generate password
        password = pm.generate_secure_password(16)
        assert len(password) == 16
        
        # Should meet all requirements
        valid, msg = pm.validate_password_strength(password)
        assert valid
        
        # Each password should be unique
        password2 = pm.generate_secure_password(16)
        assert password != password2
    
    def test_api_key_generation(self):
        """Test API key generation."""
        pm = PasswordManager()
        
        key1 = pm.generate_api_key()
        key2 = pm.generate_api_key()
        
        # Should be 64 chars (32 bytes hex encoded)
        assert len(key1) == 64
        assert len(key2) == 64
        
        # Should be different
        assert key1 != key2


class TestTokenManager:
    """Test TokenManager."""
    
    @pytest.fixture
    def token_manager(self):
        """Create a token manager with test secret."""
        # Set test secret
        os.environ["MINDSWARM_JWT_SECRET"] = "test-secret-key-for-testing-only"
        tm = TokenManager()
        yield tm
        # Clean up
        del os.environ["MINDSWARM_JWT_SECRET"]
    
    def test_access_token_generation(self, token_manager):
        """Test generating access tokens."""
        token = token_manager.generate_access_token(
            "user-123",
            "test@example.com",
            SecurityLevel.USER
        )
        
        assert isinstance(token, str)
        assert len(token) > 0
    
    def test_access_token_verification(self, token_manager):
        """Test verifying access tokens."""
        token = token_manager.generate_access_token(
            "user-123",
            "test@example.com",
            SecurityLevel.ADMIN
        )
        
        # Verify valid token
        is_valid, payload = token_manager.verify_access_token(token)
        assert is_valid
        assert payload["user_id"] == "user-123"
        assert payload["username"] == "test@example.com"
        assert payload["security_level"] == SecurityLevel.ADMIN.value
        assert payload["type"] == "access"
    
    def test_refresh_token(self, token_manager):
        """Test refresh token operations."""
        # Generate refresh token
        token = token_manager.generate_refresh_token("user-123")
        
        # Verify it
        is_valid, payload = token_manager.verify_refresh_token(token)
        assert is_valid
        assert payload["user_id"] == "user-123"
        assert payload["type"] == "refresh"
        
        # Access token should not verify as refresh
        access_token = token_manager.generate_access_token(
            "user-123",
            "test@example.com",
            SecurityLevel.USER
        )
        is_valid, _ = token_manager.verify_refresh_token(access_token)
        assert not is_valid
    
    def test_token_rotation(self, token_manager):
        """Test refresh token rotation."""
        # Generate initial refresh token
        token1 = token_manager.generate_refresh_token("user-123")
        
        # Rotate it
        token2 = token_manager.rotate_refresh_token(token1)
        assert token2 is not None
        
        # New token should be valid
        is_valid, payload = token_manager.verify_refresh_token(token2)
        assert is_valid
        assert payload["user_id"] == "user-123"
        
        # Rotate with invalid token should return None
        assert token_manager.rotate_refresh_token("invalid-token") is None
    
    def test_extract_user_info(self, token_manager):
        """Test extracting user info from token."""
        token = token_manager.generate_access_token(
            "user-123",
            "test@example.com",
            SecurityLevel.ADMIN
        )
        
        info = token_manager.extract_user_info(token)
        assert info is not None
        assert info["user_id"] == "user-123"
        assert info["username"] == "test@example.com"
        assert info["security_level"] == SecurityLevel.ADMIN