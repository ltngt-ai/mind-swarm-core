"""Tests for schema implementations."""

from datetime import datetime, timedelta, timezone

from mind_swarm.schemas import Session


class TestSession:
    """Test the Session schema."""

    def test_create_session(self):
        """Test creating a session."""
        session = Session(user_id="user123", username="testuser", auth_token="token123")

        assert session.user_id == "user123"
        assert session.username == "testuser"
        assert session.auth_token == "token123"
        assert session.session_id  # Should have auto-generated ID
        assert session.created_at
        assert session.last_activity

    def test_session_to_dict(self):
        """Test converting session to dictionary."""
        session = Session(
            session_id="session123",
            user_id="user123",
            username="testuser",
            auth_token="token123",
            current_subspace_id="subspace123",
            metadata={"key": "value"},
        )

        data = session.to_dict()
        assert data["session_id"] == "session123"
        assert data["user_id"] == "user123"
        assert data["username"] == "testuser"
        assert data["auth_token"] == "token123"
        assert data["current_subspace_id"] == "subspace123"
        assert data["metadata"] == {"key": "value"}
        assert "created_at" in data
        assert "last_activity" in data

    def test_session_from_dict(self):
        """Test creating session from dictionary."""
        now = datetime.now(timezone.utc)
        data = {
            "session_id": "session123",
            "user_id": "user123",
            "username": "testuser",
            "auth_token": "token123",
            "expires_at": (now + timedelta(hours=1)).isoformat(),
            "current_subspace_id": "subspace123",
            "metadata": {"key": "value"},
            "created_at": now.isoformat(),
            "last_activity": now.isoformat(),
        }

        session = Session.from_dict(data)
        assert session.session_id == "session123"
        assert session.user_id == "user123"
        assert session.username == "testuser"
        assert session.auth_token == "token123"
        assert session.current_subspace_id == "subspace123"
        assert session.metadata == {"key": "value"}
        assert session.expires_at
        assert session.created_at
        assert session.last_activity

    def test_session_validity(self):
        """Test session validity checks."""
        # Valid session
        session = Session(
            auth_token="token123",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        assert session.is_valid()

        # No token
        session = Session()
        assert not session.is_valid()

        # Expired
        session = Session(
            auth_token="token123",
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
        )
        assert not session.is_valid()

    def test_update_activity(self):
        """Test updating activity timestamp."""
        session = Session()
        original = session.last_activity

        # Small delay to ensure timestamp changes
        import time

        time.sleep(0.01)

        session.update_activity()
        assert session.last_activity > original
