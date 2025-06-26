"""
Task schema for representing units of work.

Provides a minimal task model following agent-first principles.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from .base import BaseSchema


@dataclass
class Task(BaseSchema):
    """
    Minimal task representation for agent coordination.
    
    Tasks are units of work that can be assigned to agents.
    This schema is intentionally minimal to maintain flexibility.
    """
    
    # Core identification
    id: str
    project_id: str
    name: str
    description: str
    
    # Assignment
    assigned_to: Optional[str] = None  # Agent ID
    created_by: str = ""  # Agent or user who created the task
    
    # Status
    status: str = "pending"  # pending, in_progress, completed, failed
    
    # Timestamps
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    
    # Flexible metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert task to dictionary."""
        return {
            "id": self.id,
            "project_id": self.project_id,
            "name": self.name,
            "description": self.description,
            "assigned_to": self.assigned_to,
            "created_by": self.created_by,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "metadata": self.metadata,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Task":
        """Create task from dictionary."""
        # Handle datetime conversion
        if data.get("created_at"):
            data["created_at"] = datetime.fromisoformat(data["created_at"])
        else:
            data["created_at"] = datetime.now(timezone.utc)
            
        if data.get("updated_at"):
            data["updated_at"] = datetime.fromisoformat(data["updated_at"])
        else:
            data["updated_at"] = datetime.now(timezone.utc)
            
        if data.get("completed_at"):
            data["completed_at"] = datetime.fromisoformat(data["completed_at"])
            
        return cls(**data)
    
    def update_status(self, status: str) -> None:
        """Update task status and timestamps."""
        self.status = status
        self.updated_at = datetime.now(timezone.utc)
        
        if status == "completed":
            self.completed_at = datetime.now(timezone.utc)
        elif status in ["pending", "in_progress"]:
            self.completed_at = None
    
    @property
    def is_completed(self) -> bool:
        """Check if task is completed."""
        return self.status == "completed"
    
    @property
    def is_assigned(self) -> bool:
        """Check if task is assigned to an agent."""
        return self.assigned_to is not None