"""Task list/scoreboard for M-brain agents.

Instead of a single "current task", this provides a list of tasks
that can be added to by knowledge brain and completed by doer brain.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any
from uuid import uuid4


class TaskStatus(Enum):
    """Status of a task in the list."""

    PENDING = "pending"  # Added by knowledge brain, waiting for doer
    IN_PROGRESS = "in_progress"  # Doer brain is working on it
    COMPLETED = "completed"  # Doer brain finished it
    BLOCKED = "blocked"  # Can't proceed, needs more info
    FAILED = "failed"  # Tried but failed


@dataclass
class Task:
    """A single task in the task list."""

    id: str = field(default_factory=lambda: str(uuid4()))
    description: str = ""
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    # FULL information package from knowledge brain
    curated_context: dict[str, Any] = field(default_factory=dict)
    expanded_knowledge: str = ""
    relevant_memory: dict[str, Any] = field(default_factory=dict)

    # Execution plan from knowledge brain
    operation_steps: list[dict[str, Any]] = field(default_factory=list)
    execution_hints: dict[str, Any] = field(default_factory=dict)

    # Tools and parameters identified by knowledge brain
    suggested_tools: list[str] = field(default_factory=list)
    required_parameters: dict[str, Any] = field(default_factory=dict)

    # Results from doer brain
    result: Any = None
    error: str | None = None

    def mark_in_progress(self) -> None:
        """Mark task as being worked on."""
        self.status = TaskStatus.IN_PROGRESS
        self.updated_at = datetime.now()

    def mark_completed(self, result: Any = None) -> None:
        """Mark task as completed."""
        self.status = TaskStatus.COMPLETED
        self.result = result
        self.updated_at = datetime.now()

    def mark_blocked(self, reason: str) -> None:
        """Mark task as blocked."""
        self.status = TaskStatus.BLOCKED
        self.error = reason
        self.updated_at = datetime.now()

    def mark_failed(self, error: str) -> None:
        """Mark task as failed."""
        self.status = TaskStatus.FAILED
        self.error = error
        self.updated_at = datetime.now()


class TaskList:
    """Manages the list of tasks for an M-brain agent."""

    def __init__(self) -> None:
        self.tasks: dict[str, Task] = {}
        self._task_order: list[str] = []  # Maintains insertion order

    def add_task(
        self,
        description: str,
        curated_context: dict[str, Any] | None = None,
        expanded_knowledge: str = "",
        relevant_memory: dict[str, Any] | None = None,
        operation_steps: list[dict[str, Any]] | None = None,
        execution_hints: dict[str, Any] | None = None,
        suggested_tools: list[str] | None = None,
        required_parameters: dict[str, Any] | None = None,
    ) -> Task:
        """Add a new task to the list with full knowledge brain context."""
        task = Task(
            description=description,
            curated_context=curated_context or {},
            expanded_knowledge=expanded_knowledge,
            relevant_memory=relevant_memory or {},
            operation_steps=operation_steps or [],
            execution_hints=execution_hints or {},
            suggested_tools=suggested_tools or [],
            required_parameters=required_parameters or {},
        )
        self.tasks[task.id] = task
        self._task_order.append(task.id)
        return task

    def get_pending_tasks(self) -> list[Task]:
        """Get all pending tasks in order they were added."""
        return [
            task for task in self.tasks.values() if task.status == TaskStatus.PENDING
        ]

    def get_task(self, task_id: str) -> Task | None:
        """Get a specific task by ID."""
        return self.tasks.get(task_id)

    def get_in_progress_tasks(self) -> list[Task]:
        """Get all tasks currently being worked on."""
        return [
            task
            for task in self.tasks.values()
            if task.status == TaskStatus.IN_PROGRESS
        ]

    def get_blocked_tasks(self) -> list[Task]:
        """Get all blocked tasks that need attention."""
        return [
            task for task in self.tasks.values() if task.status == TaskStatus.BLOCKED
        ]

    def get_completed_tasks(self) -> list[Task]:
        """Get all completed tasks."""
        return [
            task for task in self.tasks.values() if task.status == TaskStatus.COMPLETED
        ]

    def remove_task(self, task_id: str) -> bool:
        """Remove a task by ID.

        Args:
            task_id: The ID of the task to remove

        Returns:
            True if task was removed, False if not found
        """
        if task_id in self.tasks:
            del self.tasks[task_id]
            self._task_order.remove(task_id)
            return True
        return False

    def clear_completed(self) -> None:
        """Remove completed tasks from the list."""
        completed_ids = [
            task_id
            for task_id, task in self.tasks.items()
            if task.status == TaskStatus.COMPLETED
        ]
        for task_id in completed_ids:
            del self.tasks[task_id]
            self._task_order.remove(task_id)

    def get_summary(self) -> dict[str, int]:
        """Get a summary of task counts by status."""
        summary = {status.value: 0 for status in TaskStatus}
        for task in self.tasks.values():
            summary[task.status.value] += 1
        return summary

    def to_context_string(self) -> str:
        """Convert task list to a readable string for LLM context."""
        if not self.tasks:
            return "No tasks in the task list."

        lines = ["Current Task List:"]

        # Group by status
        for status in [TaskStatus.IN_PROGRESS, TaskStatus.PENDING, TaskStatus.BLOCKED]:
            status_tasks = [t for t in self.tasks.values() if t.status == status]
            if status_tasks:
                lines.append(f"\n{status.value.upper()} ({len(status_tasks)}):")
                for task in status_tasks:
                    lines.append(f"- [{task.id[:8]}] {task.description}")
                    if task.suggested_tools:
                        lines.append(f"  Tools: {', '.join(task.suggested_tools)}")
                    if task.required_parameters:
                        params = ", ".join(
                            f"{k}={v}" for k, v in task.required_parameters.items()
                        )
                        lines.append(f"  Parameters: {params}")
                    if task.error and status == TaskStatus.BLOCKED:
                        lines.append(f"  Blocked: {task.error}")

        # Add summary
        summary = self.get_summary()
        total = sum(summary.values())
        lines.append(f"\nTotal: {total} tasks")

        return "\n".join(lines)
