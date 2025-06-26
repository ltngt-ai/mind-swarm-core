"""
Repository management infrastructure.

Manages connections to runtime repositories and handles Git operations
for versioning and updates.
"""

import json
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from mindswarm.core.exceptions import RuntimeError as MindSwarmRuntimeError
from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class RepositoryInfo:
    """Information about a runtime repository."""
    name: str
    path: Path
    remote_url: Optional[str]
    branch: str
    last_updated: datetime
    is_git_repo: bool
    metadata: Dict[str, Any]


class RepositoryManager:
    """
    Manages runtime repositories and Git operations.

    Handles repository discovery, cloning, updating, and versioning
    for runtime data repositories.
    """

    def __init__(self, base_path: Path):
        """
        Initialize repository manager.

        Args:
            base_path: Base directory for runtime repositories
        """
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
        self.repositories: Dict[str, RepositoryInfo] = {}

        logger.info(
            "Repository manager initialized",
            base_path=str(self.base_path)
        )

    def discover_repositories(self) -> List[RepositoryInfo]:
        """
        Discover all repositories in the base path.

        Returns:
            List of discovered repository information
        """
        discovered = []

        for path in self.base_path.iterdir():
            if path.is_dir():
                repo_info = self._analyze_repository(path)
                if repo_info:
                    discovered.append(repo_info)
                    self.repositories[repo_info.name] = repo_info

        logger.info(
            "Repository discovery complete",
            count=len(discovered),
            repositories=[r.name for r in discovered]
        )

        return discovered

    def _analyze_repository(self, path: Path) -> Optional[RepositoryInfo]:
        """Analyze a directory to determine if it's a valid repository."""
        try:
            # Check for repository manifest
            manifest_path = path / "repository.json"
            metadata = {}

            if manifest_path.exists():
                with open(manifest_path, 'r') as f:
                    metadata = json.load(f)

            # Check if it's a Git repository
            is_git = (path / ".git").exists()
            remote_url = None
            branch = "main"

            if is_git:
                # Get remote URL
                try:
                    result = subprocess.run(
                        ["git", "remote", "get-url", "origin"],
                        cwd=path,
                        capture_output=True,
                        text=True,
                        check=True
                    )
                    remote_url = result.stdout.strip()
                except subprocess.CalledProcessError:
                    pass

                # Get current branch
                try:
                    result = subprocess.run(
                        ["git", "branch", "--show-current"],
                        cwd=path,
                        capture_output=True,
                        text=True,
                        check=True
                    )
                    branch = result.stdout.strip() or "main"
                except subprocess.CalledProcessError:
                    pass

            return RepositoryInfo(
                name=path.name,
                path=path,
                remote_url=remote_url,
                branch=branch,
                last_updated=datetime.now(timezone.utc),
                is_git_repo=is_git,
                metadata=metadata
            )

        except Exception as e:
            logger.warning(
                "Failed to analyze repository",
                path=str(path),
                error=str(e)
            )
            return None

    def clone_repository(
        self,
        remote_url: str,
        name: Optional[str] = None,
        branch: str = "main"
    ) -> RepositoryInfo:
        """
        Clone a remote repository.

        Args:
            remote_url: Git remote URL
            name: Local repository name (defaults to repo name from URL)
            branch: Branch to checkout

        Returns:
            Repository information

        Raises:
            MindSwarmRuntimeError: If cloning fails
        """
        # Extract name from URL if not provided
        if not name:
            name = Path(remote_url.rstrip('/').split('/')[-1]).stem
            if name.endswith('.git'):
                name = name[:-4]

        repo_path = self.base_path / name

        # Check if already exists
        if repo_path.exists():
            raise MindSwarmRuntimeError(
                f"Repository already exists: {name}",
                error_code="REPO_EXISTS"
            )

        try:
            # Clone repository
            logger.info(
                "Cloning repository",
                url=remote_url,
                name=name,
                branch=branch
            )

            subprocess.run(
                ["git", "clone", "-b", branch, remote_url, str(repo_path)],
                check=True,
                capture_output=True,
                text=True
            )

            # Analyze the cloned repository
            repo_info = self._analyze_repository(repo_path)
            if repo_info:
                self.repositories[name] = repo_info

                logger.info(
                    "Repository cloned successfully",
                    name=name,
                    path=str(repo_path)
                )

                return repo_info
            else:
                raise MindSwarmRuntimeError(
                    "Failed to analyze cloned repository",
                    error_code="ANALYSIS_FAILED"
                )

        except subprocess.CalledProcessError as e:
            logger.error(
                "Failed to clone repository",
                url=remote_url,
                error=e.stderr
            )
            # Clean up partial clone
            if repo_path.exists():
                import shutil
                shutil.rmtree(repo_path)

            raise MindSwarmRuntimeError(
                f"Git clone failed: {e.stderr}",
                error_code="GIT_CLONE_FAILED"
            )

    def update_repository(self, name: str) -> Tuple[bool, str]:
        """
        Update a repository by pulling latest changes.

        Args:
            name: Repository name

        Returns:
            Tuple of (success, message)
        """
        if name not in self.repositories:
            return False, f"Repository not found: {name}"

        repo_info = self.repositories[name]

        if not repo_info.is_git_repo:
            return False, "Not a Git repository"

        try:
            # Fetch latest changes
            subprocess.run(
                ["git", "fetch", "origin"],
                cwd=repo_info.path,
                check=True,
                capture_output=True
            )

            # Check if we're behind
            result = subprocess.run(
                ["git", "rev-list", "--count", f"HEAD..origin/{repo_info.branch}"],
                cwd=repo_info.path,
                capture_output=True,
                text=True,
                check=True
            )

            behind_count = int(result.stdout.strip())

            if behind_count == 0:
                return True, "Already up to date"

            # Pull changes
            result = subprocess.run(
                ["git", "pull", "origin", repo_info.branch],
                cwd=repo_info.path,
                capture_output=True,
                text=True,
                check=True
            )

            # Update repository info
            repo_info.last_updated = datetime.now(timezone.utc)

            logger.info(
                "Repository updated",
                name=name,
                commits_pulled=behind_count
            )

            return True, f"Pulled {behind_count} new commits"

        except subprocess.CalledProcessError as e:
            logger.error(
                "Failed to update repository",
                name=name,
                error=e.stderr
            )
            return False, f"Git pull failed: {e.stderr}"

    def get_repository_status(self, name: str) -> Dict[str, Any]:
        """
        Get detailed status of a repository.

        Args:
            name: Repository name

        Returns:
            Status information dictionary
        """
        if name not in self.repositories:
            return {"error": f"Repository not found: {name}"}

        repo_info = self.repositories[name]
        status = {
            "name": name,
            "path": str(repo_info.path),
            "is_git_repo": repo_info.is_git_repo,
            "last_updated": repo_info.last_updated.isoformat(),
            "metadata": repo_info.metadata
        }

        if repo_info.is_git_repo:
            try:
                # Get current commit
                result = subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    cwd=repo_info.path,
                    capture_output=True,
                    text=True,
                    check=True
                )
                status["current_commit"] = result.stdout.strip()[:8]

                # Check for uncommitted changes
                result = subprocess.run(
                    ["git", "status", "--porcelain"],
                    cwd=repo_info.path,
                    capture_output=True,
                    text=True,
                    check=True
                )
                status["has_changes"] = bool(result.stdout.strip())

                # Get branch info
                status["branch"] = repo_info.branch
                status["remote_url"] = repo_info.remote_url

            except subprocess.CalledProcessError as e:
                status["git_error"] = str(e)

        return status

    def create_repository(
        self,
        name: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> RepositoryInfo:
        """
        Create a new local repository.

        Args:
            name: Repository name
            metadata: Optional metadata for repository.json

        Returns:
            Repository information
        """
        repo_path = self.base_path / name

        if repo_path.exists():
            raise MindSwarmRuntimeError(
                f"Repository already exists: {name}",
                error_code="REPO_EXISTS"
            )

        # Create repository structure
        repo_path.mkdir(parents=True)

        # Create standard directories
        for dir_name in ["agents", "tools", "knowledge", "templates"]:
            (repo_path / dir_name).mkdir()

        # Create repository manifest
        manifest = {
            "name": name,
            "version": "1.0.0",
            "description": f"Runtime repository: {name}",
            "created": datetime.now(timezone.utc).isoformat(),
            "structure": {
                "agents": "Agent definitions",
                "tools": "Tool implementations",
                "knowledge": "Knowledge packs",
                "templates": "Template definitions"
            }
        }

        if metadata:
            manifest.update(metadata)

        with open(repo_path / "repository.json", 'w') as f:
            json.dump(manifest, f, indent=2)

        # Initialize as Git repository
        try:
            subprocess.run(
                ["git", "init"],
                cwd=repo_path,
                check=True,
                capture_output=True
            )

            # Add initial commit
            subprocess.run(
                ["git", "add", "."],
                cwd=repo_path,
                check=True,
                capture_output=True
            )

            subprocess.run(
                ["git", "commit", "-m", "Initial repository structure"],
                cwd=repo_path,
                check=True,
                capture_output=True
            )

        except subprocess.CalledProcessError:
            # Git init failed, but repository structure created
            logger.warning(
                "Failed to initialize Git repository",
                name=name
            )

        # Analyze the created repository
        repo_info = self._analyze_repository(repo_path)
        if repo_info:
            self.repositories[name] = repo_info

            logger.info(
                "Repository created",
                name=name,
                path=str(repo_path)
            )

            return repo_info
        else:
            raise MindSwarmRuntimeError(
                "Failed to analyze created repository",
                code="ANALYSIS_FAILED"
            )

    def remove_repository(self, name: str) -> bool:
        """
        Remove a repository from management (does not delete files).

        Args:
            name: Repository name

        Returns:
            True if removed, False if not found
        """
        if name in self.repositories:
            del self.repositories[name]
            logger.info("Repository removed from management", name=name)
            return True
        return False

    def list_repositories(self) -> List[str]:
        """List all managed repository names."""
        return list(self.repositories.keys())
