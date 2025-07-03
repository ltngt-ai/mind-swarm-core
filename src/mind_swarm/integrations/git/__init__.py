"""Git integration for Mind-Swarm."""

from .exceptions import GitError
from .repository import GitRepository

__all__ = ["GitRepository", "GitError"]
