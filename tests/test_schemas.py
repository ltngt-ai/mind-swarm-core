"""Tests for schema implementations."""

import pytest
from datetime import datetime, timezone, timedelta

from mindswarm.schemas import Session, Task


class TestSession:
    """Test the Session schema."""
    
    def test_create_session(self):
        """Test creating a session."""
        session = Session(
            user_id="user123",
            username="testuser",
            auth_token="token123"
        )
        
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
            current_project_id="project123",
            metadata={"key": "value"}
        )
        
        data = session.to_dict()
        assert data["session_id"] == "session123"
        assert data["user_id"] == "user123"
        assert data["username"] == "testuser"
        assert data["auth_token"] == "token123"
        assert data["current_project_id"] == "project123"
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
            "current_project_id": "project123",
            "metadata": {"key": "value"},
            "created_at": now.isoformat(),
            "last_activity": now.isoformat()
        }
        
        session = Session.from_dict(data)
        assert session.session_id == "session123"
        assert session.user_id == "user123"
        assert session.username == "testuser"
        assert session.auth_token == "token123"
        assert session.current_project_id == "project123"
        assert session.metadata == {"key": "value"}
        assert session.expires_at
        assert session.created_at
        assert session.last_activity
    
    def test_session_validity(self):
        """Test session validity checks."""
        # Valid session
        session = Session(
            auth_token="token123",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1)
        )
        assert session.is_valid()
        
        # No token
        session = Session()
        assert not session.is_valid()
        
        # Expired
        session = Session(
            auth_token="token123",
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1)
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


class TestTask:
    """Test the Task schema."""
    
    def test_create_task(self):
        """Test creating a task."""
        task = Task(
            id="task123",
            project_id="project123",
            name="Test Task",
            description="A test task",
            created_by="user123"
        )
        
        assert task.id == "task123"
        assert task.project_id == "project123"
        assert task.name == "Test Task"
        assert task.description == "A test task"
        assert task.created_by == "user123"
        assert task.status == "pending"
        assert task.created_at
        assert task.updated_at
        assert not task.completed_at
    
    def test_task_to_dict(self):
        """Test converting task to dictionary."""
        task = Task(
            id="task123",
            project_id="project123",
            name="Test Task",
            description="A test task",
            assigned_to="agent123",
            created_by="user123",
            status="in_progress",
            metadata={"priority": "high"}
        )
        
        data = task.to_dict()
        assert data["id"] == "task123"
        assert data["project_id"] == "project123"
        assert data["name"] == "Test Task"
        assert data["description"] == "A test task"
        assert data["assigned_to"] == "agent123"
        assert data["created_by"] == "user123"
        assert data["status"] == "in_progress"
        assert data["metadata"] == {"priority": "high"}
        assert "created_at" in data
        assert "updated_at" in data
    
    def test_task_from_dict(self):
        """Test creating task from dictionary."""
        now = datetime.now(timezone.utc)
        data = {
            "id": "task123",
            "project_id": "project123",
            "name": "Test Task",
            "description": "A test task",
            "assigned_to": "agent123",
            "created_by": "user123",
            "status": "completed",
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "completed_at": now.isoformat(),
            "metadata": {"priority": "high"}
        }
        
        task = Task.from_dict(data)
        assert task.id == "task123"
        assert task.project_id == "project123"
        assert task.name == "Test Task"
        assert task.status == "completed"
        assert task.completed_at
        assert task.metadata == {"priority": "high"}
    
    def test_update_status(self):
        """Test updating task status."""
        task = Task(
            id="task123",
            project_id="project123",
            name="Test Task",
            description="A test task"
        )
        
        original_updated = task.updated_at
        
        # Update to in_progress
        import time
        time.sleep(0.01)
        task.update_status("in_progress")
        assert task.status == "in_progress"
        assert task.updated_at > original_updated
        assert not task.completed_at
        
        # Update to completed
        time.sleep(0.01)
        task.update_status("completed")
        assert task.status == "completed"
        assert task.completed_at
        assert task.completed_at >= task.updated_at
    
    def test_task_properties(self):
        """Test task property methods."""
        task = Task(
            id="task123",
            project_id="project123",
            name="Test Task",
            description="A test task"
        )
        
        # Not completed
        assert not task.is_completed
        
        # Not assigned
        assert not task.is_assigned
        
        # Assign and complete
        task.assigned_to = "agent123"
        task.update_status("completed")
        
        assert task.is_completed
        assert task.is_assigned