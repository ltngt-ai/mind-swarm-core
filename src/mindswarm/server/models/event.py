"""Event models stub.

This is a placeholder for event models.
"""

from typing import Any, TypedDict


class EventContext(TypedDict, total=False):
    """Event context stub."""

    agent_id: str
    project_id: str
    task_id: str
    user_id: str


class EventFilters(TypedDict, total=False):
    """Event filters stub."""

    event_types: list[str]
    agent_ids: list[str]
    project_ids: list[str]


class EventHistoryRequest(TypedDict):
    """Event history request stub."""

    filters: EventFilters
    limit: int
    offset: int


class EventHistoryResponse(TypedDict):
    """Event history response stub."""

    events: list[Any]
    total: int


class EnhancedEvent:
    """Enhanced event stub."""

    def __init__(self, **kwargs: Any) -> None:
        self.data = kwargs

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return self.data
