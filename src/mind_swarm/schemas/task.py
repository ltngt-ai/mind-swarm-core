"""
Task schema for representing units of work.

Provides a minimal task model following agent-first principles with dynamic phases.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .base import BaseSchema


@dataclass
class TaskPhase:
    """
    Represents a phase of work within a task.

    Phases are dynamically defined by the foreman based on task requirements.
    """

    name: str
    description: str
    required_skills: list[str] = field(default_factory=list)
    agent_type_preference: str | None = None
    status: str = "pending"  # pending, active, completed, skipped
    assigned_agent_id: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert phase to dictionary."""
        return {
            "name": self.name,
            "description": self.description,
            "required_skills": self.required_skills,
            "agent_type_preference": self.agent_type_preference,
            "status": self.status,
            "assigned_agent_id": self.assigned_agent_id,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat()
            if self.completed_at
            else None,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskPhase":
        """Create phase from dictionary."""
        if data.get("started_at"):
            data["started_at"] = datetime.fromisoformat(data["started_at"])
        if data.get("completed_at"):
            data["completed_at"] = datetime.fromisoformat(data["completed_at"])
        return cls(**data)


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

    # Task categorization
    task_type: str = "general"  # feature, bugfix, docs, research, etc.
    priority: str = "medium"  # low, medium, high, urgent

    # Assignment and phases
    assigned_to: str | None = None  # Current agent ID
    created_by: str = ""  # Agent or user who created the task

    # Dynamic phases (foreman-defined)
    phases: list[TaskPhase] = field(default_factory=list)
    current_phase_index: int = 0

    # Status
    status: str = "created"  # created, assigned, in_progress, completed, under_review, merged, failed

    # Timestamps
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None

    # Workflow integration
    worktree_branch: str | None = None
    pull_request_url: str | None = None

    # Flexible metadata
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert task to dictionary."""
        return {
            "id": self.id,
            "project_id": self.project_id,
            "name": self.name,
            "description": self.description,
            "task_type": self.task_type,
            "priority": self.priority,
            "assigned_to": self.assigned_to,
            "created_by": self.created_by,
            "phases": [phase.to_dict() for phase in self.phases],
            "current_phase_index": self.current_phase_index,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "completed_at": (
                self.completed_at.isoformat() if self.completed_at else None
            ),
            "worktree_branch": self.worktree_branch,
            "pull_request_url": self.pull_request_url,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Task":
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

        # Handle phases conversion
        if data.get("phases"):
            data["phases"] = [TaskPhase.from_dict(phase) for phase in data["phases"]]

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

    @property
    def current_phase(self) -> TaskPhase | None:
        """Get the current active phase."""
        if 0 <= self.current_phase_index < len(self.phases):
            return self.phases[self.current_phase_index]
        return None

    @property
    def has_phases(self) -> bool:
        """Check if task has phases defined."""
        return len(self.phases) > 0

    def add_phase(self, phase: TaskPhase) -> None:
        """Add a new phase to the task."""
        self.phases.append(phase)
        self.updated_at = datetime.now(timezone.utc)

    def advance_to_next_phase(self) -> bool:
        """Advance to the next phase. Returns True if successful."""
        if self.current_phase:
            self.current_phase.status = "completed"
            self.current_phase.completed_at = datetime.now(timezone.utc)

        if self.current_phase_index + 1 < len(self.phases):
            self.current_phase_index += 1
            if self.current_phase:
                self.current_phase.status = "active"
                self.current_phase.started_at = datetime.now(timezone.utc)
            self.updated_at = datetime.now(timezone.utc)
            return True
        return False

    def assign_agent_to_current_phase(self, agent_id: str) -> bool:
        """Assign an agent to the current phase."""
        if self.current_phase:
            self.current_phase.assigned_agent_id = agent_id
            self.assigned_to = agent_id
            self.updated_at = datetime.now(timezone.utc)
            return True
        return False
