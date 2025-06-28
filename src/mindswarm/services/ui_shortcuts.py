"""
UI Shortcuts Service for fast-path operations.

This service handles UI shortcuts that can be processed directly
without going through the full agent loop for performance.
"""

from collections.abc import Callable
from typing import Any

from mindswarm.core import get_logger

logger = get_logger(__name__)


class UIShortcutService:
    """Service for handling UI shortcuts and fast-path operations."""

    def __init__(self) -> None:
        """Initialize the UI shortcuts service."""
        self.shortcuts: dict[str, Callable[..., Any]] = {
            "list_projects": self._list_projects_shortcut,
            "get_project": self._get_project_shortcut,
        }

    async def handle_shortcut(
        self, shortcut_name: str, **kwargs: Any
    ) -> dict[str, Any] | None:
        """Handle a UI shortcut operation."""
        if shortcut_name in self.shortcuts:
            try:
                result = await self.shortcuts[shortcut_name](**kwargs)
                return result  # type: ignore[no-any-return]
            except Exception as e:
                logger.error(f"Error handling shortcut {shortcut_name}: {e}")
                return {"error": f"Shortcut failed: {str(e)}"}
        return None

    async def _list_projects_shortcut(self, **kwargs: Any) -> dict[str, Any]:
        """Fast path for listing projects."""
        # For now, delegate to the tool
        try:
            from mindswarm.tools.ui.list_projects import ListProjectsTool  # type: ignore[import-not-found]

            tool = ListProjectsTool()
            result = await tool.execute_async(**kwargs)
            return result  # type: ignore[no-any-return]
        except Exception as e:
            logger.error(f"Error in list_projects shortcut: {e}")
            return {"error": f"Failed to list projects: {str(e)}"}

    async def _get_project_shortcut(
        self, project_id: str, **kwargs: Any
    ) -> dict[str, Any]:
        """Fast path for getting a specific project."""
        # Placeholder for future implementation
        return {"error": "get_project shortcut not implemented yet"}
