"""
Task service for managing project tasks with dynamic phases.

Provides task CRUD operations, agent assignment, and phase management
following agent-first principles.
"""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mind_swarm.core.logging import get_logger
from mind_swarm.schemas.task import Task, TaskPhase

logger = get_logger(__name__)


class TaskService:
    """Service for managing tasks in a project."""

    def __init__(self, project_path: str):
        """Initialize task service for a project.

        Args:
            project_path: Path to the project directory
        """
        self.project_path = Path(project_path)
        from mind_swarm.utils.constants import PROJECT_MARKER_DIR

        self.tasks_dir = self.project_path / PROJECT_MARKER_DIR / "tasks"
        self.tasks_dir.mkdir(parents=True, exist_ok=True)

        # Task index for quick lookups
        self.index_file = self.tasks_dir / "index.json"
        self._ensure_index()

    def _ensure_index(self) -> None:
        """Ensure task index exists."""
        if not self.index_file.exists():
            self._save_index({})

    def _load_index(self) -> dict[str, str]:
        """Load task index mapping task_id -> filename."""
        try:
            with open(self.index_file) as f:
                data: dict[str, str] = json.load(f)
                return data
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def _save_index(self, index: dict[str, str]) -> None:
        """Save task index."""
        with open(self.index_file, "w") as f:
            json.dump(index, f, indent=2)

    def _generate_task_id(self) -> str:
        """Generate a unique task ID."""
        return f"task_{uuid.uuid4().hex[:12]}"

    def _get_task_file(self, task_id: str) -> Path:
        """Get the file path for a task."""
        return self.tasks_dir / f"{task_id}.json"

    def create_task(
        self,
        project_id: str,
        name: str,
        description: str,
        created_by: str,
        task_type: str = "general",
        priority: str = "medium",
        **metadata: Any,
    ) -> Task:
        """Create a new task.

        Args:
            project_id: Project identifier
            name: Task name/title
            description: Detailed task description
            created_by: Agent/user who created the task
            task_type: Type of task (feature, bugfix, docs, etc.)
            priority: Task priority (low, medium, high, urgent)
            **metadata: Additional task metadata

        Returns:
            Created Task object
        """
        task_id = self._generate_task_id()

        task = Task(
            id=task_id,
            project_id=project_id,
            name=name,
            description=description,
            task_type=task_type,
            priority=priority,
            created_by=created_by,
            metadata=metadata,
        )

        # Save task
        self._save_task(task)

        logger.info(f"Created task {task_id}: {name}")
        return task

    def get_task(self, task_id: str) -> Task | None:
        """Get a task by ID.

        Args:
            task_id: Task identifier

        Returns:
            Task object or None if not found
        """
        task_file = self._get_task_file(task_id)
        if not task_file.exists():
            return None

        try:
            with open(task_file) as f:
                data = json.load(f)
            return Task.from_dict(data)
        except (FileNotFoundError, json.JSONDecodeError) as e:
            logger.error(f"Failed to load task {task_id}: {e}")
            return None

    def update_task(self, task: Task) -> bool:
        """Update an existing task.

        Args:
            task: Task object to update

        Returns:
            True if successful, False otherwise
        """
        task.updated_at = datetime.now(timezone.utc)
        return self._save_task(task)

    def _save_task(self, task: Task) -> bool:
        """Save a task to disk.

        Args:
            task: Task to save

        Returns:
            True if successful, False otherwise
        """
        try:
            task_file = self._get_task_file(task.id)
            with open(task_file, "w") as f:
                json.dump(task.to_dict(), f, indent=2)

            # Update index
            index = self._load_index()
            index[task.id] = f"{task.id}.json"
            self._save_index(index)

            return True
        except Exception as e:
            logger.error(f"Failed to save task {task.id}: {e}")
            return False

    def list_tasks(
        self,
        status_filter: str | None = None,
        assigned_to: str | None = None,
        task_type: str | None = None,
        priority: str | None = None,
    ) -> list[Task]:
        """List tasks with optional filtering.

        Args:
            status_filter: Filter by status
            assigned_to: Filter by assigned agent
            task_type: Filter by task type
            priority: Filter by priority

        Returns:
            List of matching tasks
        """
        tasks = []
        index = self._load_index()

        for task_id in index:
            task = self.get_task(task_id)
            if not task:
                continue

            # Apply filters
            if status_filter and task.status != status_filter:
                continue
            if assigned_to and task.assigned_to != assigned_to:
                continue
            if task_type and task.task_type != task_type:
                continue
            if priority and task.priority != priority:
                continue

            tasks.append(task)

        # Sort by creation date (newest first)
        tasks.sort(key=lambda t: t.created_at, reverse=True)
        return tasks

    def assign_task(self, task_id: str, agent_id: str) -> bool:
        """Assign a task to an agent.

        Args:
            task_id: Task identifier
            agent_id: Agent identifier

        Returns:
            True if successful, False otherwise
        """
        task = self.get_task(task_id)
        if not task:
            return False

        task.assigned_to = agent_id
        task.status = "assigned"

        # If task has phases, assign to current phase
        if task.current_phase:
            task.assign_agent_to_current_phase(agent_id)

        return self.update_task(task)

    def update_task_status(self, task_id: str, status: str) -> bool:
        """Update task status.

        Args:
            task_id: Task identifier
            status: New status

        Returns:
            True if successful, False otherwise
        """
        task = self.get_task(task_id)
        if not task:
            return False

        task.update_status(status)
        return self.update_task(task)

    def define_task_phases(self, task_id: str, phases: list[dict[str, Any]]) -> bool:
        """Define phases for a task (foreman intelligence).

        Args:
            task_id: Task identifier
            phases: List of phase definitions

        Returns:
            True if successful, False otherwise
        """
        task = self.get_task(task_id)
        if not task:
            return False

        # Clear existing phases
        task.phases = []
        task.current_phase_index = 0

        # Add new phases
        for phase_data in phases:
            phase = TaskPhase(
                name=phase_data["name"],
                description=phase_data["description"],
                required_skills=phase_data.get("required_skills", []),
                agent_type_preference=phase_data.get("agent_type_preference"),
            )
            task.add_phase(phase)

        # Activate first phase if any
        if task.phases:
            task.phases[0].status = "active"
            task.phases[0].started_at = datetime.now(timezone.utc)

        return self.update_task(task)

    def advance_task_phase(self, task_id: str) -> bool:
        """Advance task to the next phase.

        Args:
            task_id: Task identifier

        Returns:
            True if advanced, False if no more phases
        """
        task = self.get_task(task_id)
        if not task:
            return False

        success = task.advance_to_next_phase()
        if success:
            self.update_task(task)
        return success

    def get_tasks_for_agent(self, agent_id: str) -> list[Task]:
        """Get all tasks assigned to an agent.

        Args:
            agent_id: Agent identifier

        Returns:
            List of assigned tasks
        """
        return self.list_tasks(assigned_to=agent_id)

    def get_active_tasks(self) -> list[Task]:
        """Get all active tasks (assigned or in progress).

        Returns:
            List of active tasks
        """
        all_tasks = self.list_tasks()
        return [t for t in all_tasks if t.status in ["assigned", "in_progress"]]

    def delete_task(self, task_id: str) -> bool:
        """Delete a task.

        Args:
            task_id: Task identifier

        Returns:
            True if successful, False otherwise
        """
        try:
            task_file = self._get_task_file(task_id)
            if task_file.exists():
                task_file.unlink()

            # Update index
            index = self._load_index()
            index.pop(task_id, None)
            self._save_index(index)

            logger.info(f"Deleted task {task_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete task {task_id}: {e}")
            return False
