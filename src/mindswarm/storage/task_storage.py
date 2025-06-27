"""Task storage implementation for agent-first task system."""

import json
import re
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime

from mindswarm.schemas.task import Task
from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


class DateTimeEncoder(json.JSONEncoder):
    """JSON encoder that handles datetime objects."""
    
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


class TaskStorage:
    """
    Simple JSON-based task storage - tasks are lightweight.
    
    Tasks are stored as individual JSON files in the project's
    .mindswarm/tasks directory. This keeps task data close to
    the project and allows for easy debugging and inspection.
    """
    
    @staticmethod
    def sanitize_task_id(task_id: str) -> str:
        """
        Sanitize task ID to prevent path traversal attacks.
        
        Args:
            task_id: Raw task ID
            
        Returns:
            Sanitized task ID safe for use in file paths
            
        Raises:
            ValueError: If task_id is invalid
        """
        if not task_id:
            raise ValueError("Task ID cannot be empty")
        
        # Remove any path separators and parent directory references
        sanitized = re.sub(r'[/\\]', '_', task_id)
        sanitized = re.sub(r'\.\.', '', sanitized)
        
        # Only allow alphanumeric, dash, underscore
        sanitized = re.sub(r'[^a-zA-Z0-9_-]', '', sanitized)
        
        if not sanitized:
            raise ValueError(f"Invalid task ID: {task_id}")
        
        return sanitized
    
    def __init__(self, project_path: Path):
        """
        Initialize task storage for a project.
        
        Args:
            project_path: Path to the project root directory
        """
        self.project_path = project_path
        self.tasks_dir = project_path / ".mindswarm" / "tasks"
        self.tasks_dir.mkdir(parents=True, exist_ok=True)
    
    async def create_task(self, task: Task) -> Task:
        """
        Create or update a task.
        
        Args:
            task: Task to create or update
            
        Returns:
            The created/updated task
        """
        safe_id = self.sanitize_task_id(task.id)
        task_file = self.tasks_dir / f"{safe_id}.json"
        task_data = task.to_dict()
        
        task_file.write_text(
            json.dumps(task_data, cls=DateTimeEncoder, indent=2)
        )
        
        return task
    
    async def update_task(self, task: Task) -> Task:
        """
        Update an existing task.
        
        This is an alias for create_task since it handles both create and update.
        
        Args:
            task: Task to update
            
        Returns:
            The updated task
        """
        return await self.create_task(task)
    
    async def get_task(self, task_id: str) -> Optional[Task]:
        """
        Retrieve a task by ID.
        
        Args:
            task_id: Task ID to retrieve
            
        Returns:
            Task if found, None otherwise
        """
        try:
            safe_id = self.sanitize_task_id(task_id)
        except ValueError:
            return None
            
        task_file = self.tasks_dir / f"{safe_id}.json"
        
        if not task_file.exists():
            return None
        
        try:
            data = json.loads(task_file.read_text())
            return Task.from_dict(data)
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            # Log error but don't crash
            logger.error(f"Error loading task {safe_id}: {e}", extra={
                "task_id": task_id,
                "file_path": str(task_file),
                "error_type": type(e).__name__
            })
            return None
    
    async def update_task_metadata(self, task_id: str, metadata: Dict[str, Any]) -> Optional[Task]:
        """
        Update task metadata (merge with existing).
        
        This is the primary way Task Managers persist information
        between wake cycles.
        
        Args:
            task_id: Task ID to update
            metadata: Metadata to merge with existing
            
        Returns:
            Updated task if found, None otherwise
        """
        task = await self.get_task(task_id)
        if not task:
            return None
        
        # Merge metadata
        task.metadata.update(metadata)
        
        # Save updated task
        await self.create_task(task)
        return task
    
    async def list_project_tasks(self) -> List[Task]:
        """
        List all tasks in the project.
        
        Returns:
            List of tasks sorted by creation date
        """
        tasks = []
        
        if not self.tasks_dir.exists():
            return tasks
        
        for task_file in self.tasks_dir.glob("*.json"):
            try:
                data = json.loads(task_file.read_text())
                task = Task.from_dict(data)
                tasks.append(task)
            except Exception as e:
                # Log error but continue
                logger.error(f"Error loading task from {task_file}: {e}", extra={
                    "file_path": str(task_file),
                    "error_type": type(e).__name__
                })
                continue
        
        # Sort by creation date
        return sorted(tasks, key=lambda t: t.created_at)
    
    async def delete_task(self, task_id: str) -> bool:
        """
        Delete a task.
        
        Args:
            task_id: Task ID to delete
            
        Returns:
            True if deleted, False if not found
        """
        try:
            safe_id = self.sanitize_task_id(task_id)
        except ValueError:
            return False
            
        task_file = self.tasks_dir / f"{safe_id}.json"
        
        if task_file.exists():
            task_file.unlink()
            return True
        
        return False
    
    async def get_tasks_by_manager(self, task_manager_id: str) -> List[Task]:
        """
        Get all tasks managed by a specific Task Manager.
        
        Args:
            task_manager_id: FQN of the Task Manager
            
        Returns:
            List of tasks managed by this agent
        """
        all_tasks = await self.list_project_tasks()
        return [
            task for task in all_tasks 
            if task.task_manager_id == task_manager_id
        ]