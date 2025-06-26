"""Tests for repository manager."""

import pytest
import tempfile
import subprocess
from pathlib import Path
from datetime import datetime

from mindswarm.runtime import RepositoryManager, RepositoryInfo
from mindswarm.core.exceptions import RuntimeError as MindSwarmRuntimeError


class TestRepositoryManager:
    """Test the repository manager."""
    
    @pytest.fixture
    def temp_base_dir(self):
        """Create a temporary base directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)
    
    @pytest.fixture
    def manager(self, temp_base_dir):
        """Create a repository manager."""
        return RepositoryManager(temp_base_dir)
    
    def create_test_repo(self, base_path: Path, name: str, init_git: bool = True):
        """Create a test repository."""
        repo_path = base_path / name
        repo_path.mkdir()
        
        # Create standard directories
        for dir_name in ["agents", "tools", "knowledge", "templates"]:
            (repo_path / dir_name).mkdir()
        
        # Create manifest
        manifest = {
            "name": name,
            "version": "1.0.0",
            "description": f"Test repository {name}"
        }
        
        import json
        with open(repo_path / "repository.json", 'w') as f:
            json.dump(manifest, f, indent=2)
        
        # Initialize git if requested
        if init_git:
            subprocess.run(["git", "init"], cwd=repo_path, capture_output=True)
            subprocess.run(["git", "checkout", "-b", "main"], cwd=repo_path, capture_output=True)
            subprocess.run(["git", "add", "."], cwd=repo_path, capture_output=True)
            subprocess.run(
                ["git", "commit", "-m", "Initial commit"],
                cwd=repo_path,
                capture_output=True
            )
        
        return repo_path
    
    def test_discover_repositories(self, manager, temp_base_dir):
        """Test discovering repositories."""
        # Create test repositories
        self.create_test_repo(temp_base_dir, "repo1")
        self.create_test_repo(temp_base_dir, "repo2", init_git=False)
        
        # Discover
        repos = manager.discover_repositories()
        
        assert len(repos) == 2
        repo_names = [r.name for r in repos]
        assert "repo1" in repo_names
        assert "repo2" in repo_names
        
        # Check git status
        repo1 = next(r for r in repos if r.name == "repo1")
        repo2 = next(r for r in repos if r.name == "repo2")
        assert repo1.is_git_repo
        assert not repo2.is_git_repo
    
    def test_analyze_repository(self, manager, temp_base_dir):
        """Test analyzing a repository."""
        repo_path = self.create_test_repo(temp_base_dir, "test-repo")
        
        # Analyze
        info = manager._analyze_repository(repo_path)
        
        assert info is not None
        assert info.name == "test-repo"
        assert info.path == repo_path
        assert info.is_git_repo
        assert isinstance(info.last_updated, datetime)
        assert "name" in info.metadata
    
    def test_create_repository(self, manager):
        """Test creating a new repository."""
        repo_info = manager.create_repository(
            "new-repo",
            metadata={"author": "Test"}
        )
        
        assert repo_info.name == "new-repo"
        assert repo_info.path.exists()
        assert (repo_info.path / "agents").exists()
        assert (repo_info.path / "tools").exists()
        assert (repo_info.path / "repository.json").exists()
        assert repo_info.is_git_repo
    
    def test_create_duplicate_repository(self, manager):
        """Test creating duplicate repository."""
        manager.create_repository("test-repo")
        
        with pytest.raises(MindSwarmRuntimeError) as exc_info:
            manager.create_repository("test-repo")
        
        assert "already exists" in str(exc_info.value)
    
    def test_clone_repository(self, manager, temp_base_dir):
        """Test cloning a repository."""
        # Create a source repo to clone from
        source_path = self.create_test_repo(temp_base_dir, "source-repo")
        
        # Clone it
        repo_info = manager.clone_repository(
            f"file://{source_path}",
            name="cloned-repo"
        )
        
        assert repo_info.name == "cloned-repo"
        assert repo_info.path.exists()
        assert repo_info.is_git_repo
        assert repo_info.remote_url == f"file://{source_path}"
    
    def test_clone_existing_repository(self, manager):
        """Test cloning to existing directory."""
        # Create directory
        manager.create_repository("existing")
        
        with pytest.raises(MindSwarmRuntimeError) as exc_info:
            manager.clone_repository(
                "https://example.com/repo.git",
                name="existing"
            )
        
        assert "already exists" in str(exc_info.value)
    
    def test_update_repository(self, manager, temp_base_dir):
        """Test updating a repository."""
        # Create source and clone
        source_path = self.create_test_repo(temp_base_dir, "source")
        
        # Clone it
        manager.clone_repository(f"file://{source_path}", name="clone")
        
        # Make change in source
        (source_path / "newfile.txt").write_text("New content")
        subprocess.run(
            ["git", "add", "newfile.txt"],
            cwd=source_path,
            capture_output=True
        )
        subprocess.run(
            ["git", "commit", "-m", "Add new file"],
            cwd=source_path,
            capture_output=True
        )
        
        # Update clone
        success, message = manager.update_repository("clone")
        
        assert success
        assert "1 new commits" in message
        
        # Check file was pulled
        clone_path = manager.repositories["clone"].path
        assert (clone_path / "newfile.txt").exists()
    
    def test_update_nonexistent_repository(self, manager):
        """Test updating non-existent repository."""
        success, message = manager.update_repository("nonexistent")
        
        assert not success
        assert "not found" in message.lower()
    
    def test_get_repository_status(self, manager, temp_base_dir):
        """Test getting repository status."""
        repo_path = self.create_test_repo(temp_base_dir, "status-test")
        manager.discover_repositories()
        
        # Get status
        status = manager.get_repository_status("status-test")
        
        assert status["name"] == "status-test"
        assert status["is_git_repo"]
        assert "current_commit" in status
        assert not status["has_changes"]
        
        # Make changes
        (repo_path / "newfile.txt").write_text("test")
        
        # Check status again
        status = manager.get_repository_status("status-test")
        assert status["has_changes"]
    
    def test_get_status_nonexistent(self, manager):
        """Test getting status of non-existent repository."""
        status = manager.get_repository_status("nonexistent")
        
        assert "error" in status
        assert "not found" in status["error"].lower()
    
    def test_remove_repository(self, manager):
        """Test removing repository from management."""
        manager.create_repository("test-repo")
        assert "test-repo" in manager.list_repositories()
        
        # Remove
        assert manager.remove_repository("test-repo")
        assert "test-repo" not in manager.list_repositories()
        
        # Remove non-existent
        assert not manager.remove_repository("nonexistent")
    
    def test_list_repositories(self, manager, temp_base_dir):
        """Test listing repositories."""
        # Create repos
        self.create_test_repo(temp_base_dir, "repo1")
        self.create_test_repo(temp_base_dir, "repo2")
        manager.discover_repositories()
        
        repos = manager.list_repositories()
        assert len(repos) == 2
        assert "repo1" in repos
        assert "repo2" in repos