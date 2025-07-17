"""
Subspace schema for Mind-Swarm.

Subspaces are user-owned sandboxed folders where agents live and work.
Each subspace has:
- A 'work' directory for git repositories
- A 'home' directory with subdirectories for each agent
- At least one agent (the subspace mayor) to manage the subspace
"""

from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, validator


class SubspaceBase(BaseModel):
    """Base subspace model with common fields."""

    name: str = Field(
        ...,
        description="Unique subspace identifier (used in email addresses)",
        pattern="^[a-zA-Z0-9][a-zA-Z0-9_-]*$",
        min_length=1,
        max_length=50,
    )
    owner_id: str = Field(..., description="User ID who owns this subspace")
    display_name: str = Field(
        ..., description="Human-friendly display name", min_length=1, max_length=100
    )
    description: str | None = Field(
        None, description="Subspace description", max_length=500
    )
    base_path: Path = Field(..., description="Absolute path to subspace root directory")

    @validator("base_path")  # type: ignore[misc]
    def validate_base_path(cls, v: Path) -> Path:
        """Ensure base_path is absolute."""
        if not v.is_absolute():
            raise ValueError("base_path must be an absolute path")
        return v


class SubspaceCreate(BaseModel):
    """Model for creating a new subspace."""

    name: str = Field(
        ...,
        description="Unique subspace identifier",
        pattern="^[a-zA-Z0-9][a-zA-Z0-9_-]*$",
        min_length=1,
        max_length=50,
    )
    owner_id: str = Field(..., description="User ID who owns this subspace")
    display_name: str = Field(
        ..., description="Human-friendly display name", min_length=1, max_length=100
    )
    description: str | None = Field(
        None, description="Subspace description", max_length=500
    )
    mayor_config: dict[str, Any] | None = Field(
        None, description="Configuration for the subspace mayor agent"
    )


class SubspaceUpdate(BaseModel):
    """Model for updating an existing subspace."""

    display_name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)


class Subspace(SubspaceBase):
    """Complete subspace model with all fields."""

    created_at: datetime = Field(..., description="When the subspace was created")
    updated_at: datetime = Field(..., description="When the subspace was last updated")
    mayor_agent_id: str = Field(..., description="Agent ID of the subspace mayor")
    agent_ids: list[str] = Field(
        default_factory=list, description="List of all agent IDs in this subspace"
    )
    work_path: Path = Field(..., description="Path to work directory (for git repos)")
    home_path: Path = Field(..., description="Path to home directory (for agent homes)")
    is_sandboxed: bool = Field(
        False, description="Whether the subspace is properly sandboxed (TODO)"
    )

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat(), Path: lambda v: str(v)}

    @property
    def agent_count(self) -> int:
        """Number of agents in this subspace."""
        return len(self.agent_ids)


class SubspaceInfo(BaseModel):
    """Lightweight subspace information for listings."""

    name: str
    owner_id: str
    display_name: str
    description: str | None
    agent_count: int
    mayor_agent_id: str
    created_at: datetime

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat()}
