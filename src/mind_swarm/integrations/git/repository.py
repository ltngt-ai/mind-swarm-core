"""Git repository operations."""

import asyncio
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from mind_swarm.core.logging import get_logger

from .exceptions import GitBranchError, GitCommandError, GitError, GitNotInitializedError

logger = get_logger(__name__)


class GitRepository:
    """Async git repository wrapper."""
    
    def __init__(self, path: Path):
        """Initialize git repository at given path."""
        self.path = path.resolve()
        
    async def is_initialized(self) -> bool:
        """Check if directory is a git repository."""
        git_dir = self.path / ".git"
        return git_dir.exists() and git_dir.is_dir()
    
    async def _run_command(self, *args: str) -> Tuple[str, str]:
        """Run git command and return stdout, stderr."""
        cmd = ["git", "-C", str(self.path)] + list(args)
        
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}  # Disable password prompts
            )
            stdout, stderr = await proc.communicate()
            
            stdout_str = stdout.decode("utf-8", errors="replace").strip()
            stderr_str = stderr.decode("utf-8", errors="replace").strip()
            
            if proc.returncode != 0:
                raise GitCommandError(f"Git command failed: {' '.join(cmd)}\n{stderr_str}")
                
            return stdout_str, stderr_str
            
        except FileNotFoundError:
            raise GitError("Git is not installed or not in PATH")
        except Exception as e:
            raise GitError(f"Failed to run git command: {e}")
    
    async def init(self, initial_branch: str = "main") -> Dict[str, Any]:
        """Initialize a new git repository."""
        if await self.is_initialized():
            return {
                "status": "success",
                "message": "Repository already initialized"
            }
        
        await self._run_command("init", "--initial-branch", initial_branch)
        return {
            "status": "success",
            "message": f"Initialized empty Git repository with branch '{initial_branch}'"
        }
    
    async def get_current_branch(self) -> str:
        """Get the current branch name."""
        stdout, _ = await self._run_command("rev-parse", "--abbrev-ref", "HEAD")
        return stdout
    
    async def list_branches(self, all_branches: bool = False) -> List[Dict[str, Any]]:
        """List git branches."""
        args = ["branch", "--format=%(refname:short)|%(HEAD)|%(committerdate:iso)|%(subject)"]
        if all_branches:
            args.append("-a")
            
        stdout, _ = await self._run_command(*args)
        
        branches = []
        current_branch = None
        
        for line in stdout.split("\n"):
            if not line.strip():
                continue
                
            parts = line.split("|", 3)
            if len(parts) >= 4:
                name, is_current, date, subject = parts
                is_current = is_current.strip() == "*"
                
                branch_info = {
                    "name": name.strip(),
                    "is_current": is_current,
                    "last_commit_date": date.strip(),
                    "last_commit_message": subject.strip()
                }
                
                if is_current:
                    current_branch = name.strip()
                    
                branches.append(branch_info)
        
        return branches
    
    async def create_branch(self, branch_name: str, from_branch: Optional[str] = None) -> Dict[str, Any]:
        """Create a new branch."""
        # Check if branch already exists
        try:
            await self._run_command("rev-parse", "--verify", f"refs/heads/{branch_name}")
            raise GitBranchError(f"Branch '{branch_name}' already exists")
        except GitCommandError:
            # Branch doesn't exist, which is what we want
            pass
        
        args = ["branch", branch_name]
        if from_branch:
            args.append(from_branch)
            
        await self._run_command(*args)
        
        return {
            "status": "success",
            "message": f"Created branch '{branch_name}'" + (f" from '{from_branch}'" if from_branch else "")
        }
    
    async def checkout_branch(self, branch_name: str, create: bool = False) -> Dict[str, Any]:
        """Checkout a branch."""
        args = ["checkout"]
        if create:
            args.append("-b")
        args.append(branch_name)
        
        await self._run_command(*args)
        
        return {
            "status": "success",
            "message": f"Switched to branch '{branch_name}'"
        }
    
    async def delete_branch(self, branch_name: str, force: bool = False) -> Dict[str, Any]:
        """Delete a branch."""
        current = await self.get_current_branch()
        if current == branch_name:
            raise GitBranchError("Cannot delete the currently checked out branch")
        
        args = ["branch", "-d" if not force else "-D", branch_name]
        await self._run_command(*args)
        
        return {
            "status": "success",
            "message": f"Deleted branch '{branch_name}'"
        }
    
    async def add_files(self, paths: List[str], update: bool = False) -> Dict[str, Any]:
        """Add files to staging area."""
        if not paths and not update:
            raise GitError("No files specified to add")
        
        args = ["add"]
        if update:
            args.append("-u")
        else:
            args.extend(paths)
            
        await self._run_command(*args)
        
        return {
            "status": "success",
            "message": f"Added {len(paths)} files to staging area" if paths else "Updated tracked files"
        }
    
    async def commit(self, message: str, amend: bool = False) -> Dict[str, Any]:
        """Create a commit."""
        if not message and not amend:
            raise GitError("Commit message is required")
        
        args = ["commit"]
        if amend:
            args.append("--amend")
        if message:
            args.extend(["-m", message])
            
        try:
            stdout, _ = await self._run_command(*args)
            
            # Extract commit hash from output
            commit_hash = None
            for line in stdout.split("\n"):
                if line.startswith("["):
                    # Format: [branch hash] message
                    parts = line.split("]", 1)[0].split()
                    if len(parts) >= 2:
                        commit_hash = parts[1]
                        break
                        
            return {
                "status": "success",
                "message": "Created commit" if not amend else "Amended commit",
                "commit_hash": commit_hash
            }
        except GitCommandError as e:
            if "nothing to commit" in str(e):
                return {
                    "status": "error",
                    "message": "Nothing to commit, working tree clean"
                }
            raise
    
    async def get_status(self) -> Dict[str, Any]:
        """Get repository status."""
        # Get branch info
        try:
            current_branch = await self.get_current_branch()
        except GitCommandError:
            current_branch = None
            
        # Get status
        stdout, _ = await self._run_command("status", "--porcelain=v1")
        
        staged = []
        unstaged = []
        untracked = []
        
        for line in stdout.split("\n"):
            if not line:
                continue
                
            status = line[:2]
            filename = line[3:]
            
            if status[0] != " " and status[0] != "?":
                staged.append({"file": filename, "status": status[0]})
            if status[1] != " " and status[1] != "?":
                unstaged.append({"file": filename, "status": status[1]})
            if status == "??":
                untracked.append(filename)
        
        return {
            "current_branch": current_branch,
            "staged_files": staged,
            "unstaged_files": unstaged,
            "untracked_files": untracked,
            "is_clean": not (staged or unstaged or untracked)
        }
    
    async def get_diff(self, staged: bool = False, path: Optional[str] = None) -> str:
        """Get diff of changes."""
        args = ["diff"]
        if staged:
            args.append("--staged")
        if path:
            args.append(path)
            
        stdout, _ = await self._run_command(*args)
        return stdout
    
    async def get_log(self, limit: int = 10, oneline: bool = False) -> List[Dict[str, Any]]:
        """Get commit log."""
        args = ["log", f"--max-count={limit}"]
        
        if oneline:
            args.append("--oneline")
            stdout, _ = await self._run_command(*args)
            
            commits = []
            for line in stdout.split("\n"):
                if line:
                    parts = line.split(" ", 1)
                    commits.append({
                        "hash": parts[0],
                        "message": parts[1] if len(parts) > 1 else ""
                    })
            return commits
        else:
            args.append("--pretty=format:%H|%an|%ae|%at|%s")
            stdout, _ = await self._run_command(*args)
            
            commits = []
            for line in stdout.split("\n"):
                if line:
                    parts = line.split("|", 4)
                    if len(parts) >= 5:
                        commits.append({
                            "hash": parts[0],
                            "author_name": parts[1],
                            "author_email": parts[2],
                            "timestamp": parts[3],
                            "message": parts[4]
                        })
            return commits
    
    async def stash_changes(self, message: Optional[str] = None) -> Dict[str, Any]:
        """Stash current changes."""
        args = ["stash", "push"]
        if message:
            args.extend(["-m", message])
            
        stdout, _ = await self._run_command(*args)
        
        if "No local changes to save" in stdout:
            return {
                "status": "info",
                "message": "No changes to stash"
            }
            
        return {
            "status": "success",
            "message": "Stashed changes"
        }
    
    async def list_stashes(self) -> List[Dict[str, Any]]:
        """List all stashes."""
        stdout, _ = await self._run_command("stash", "list")
        
        stashes = []
        for line in stdout.split("\n"):
            if line:
                # Format: stash@{n}: WIP on branch: hash message
                parts = line.split(":", 2)
                if len(parts) >= 2:
                    stash_ref = parts[0].strip()
                    description = parts[1].strip() + (": " + parts[2].strip() if len(parts) > 2 else "")
                    stashes.append({
                        "ref": stash_ref,
                        "description": description
                    })
                    
        return stashes