"""Git integration exceptions."""


class GitError(Exception):
    """Base exception for git operations."""

    pass


class GitNotInitializedError(GitError):
    """Raised when git repository is not initialized."""

    pass


class GitCommandError(GitError):
    """Raised when a git command fails."""

    pass


class GitBranchError(GitError):
    """Raised for branch-related errors."""

    pass


class GitMergeError(GitError):
    """Raised for merge-related errors."""

    pass
