# Agent Sandboxing Implementation Plan

## Overview

This document outlines the step-by-step implementation plan for introducing Bubblewrap-based sandboxing to Mind-Swarm agents. The goal is to completely isolate agents within their subspaces with no ability to access system paths.

## Phase 1: Foundation (Week 1)

### 1.1 System Requirements

**Task**: Update system dependencies
```bash
# Add to system requirements
sudo apt-get install bubblewrap  # Ubuntu/Debian
# or
sudo dnf install bubblewrap      # Fedora
```

**Files to update**:
- `README.md` - Add bubblewrap to prerequisites
- `docs/installation.md` - Add installation instructions
- `Dockerfile` (if exists) - Add bubblewrap installation

### 1.2 Core Sandbox Service

**Create**: `src/mind_swarm/sandbox/`

```python
# src/mind_swarm/sandbox/__init__.py
from .sandbox_manager import SandboxManager
from .agent_sandbox import AgentSandbox

__all__ = ["SandboxManager", "AgentSandbox"]
```

```python
# src/mind_swarm/sandbox/sandbox_manager.py
"""
Centralized sandbox management for all agents.
Handles creation, lifecycle, and cleanup of sandboxed environments.
"""

from pathlib import Path
from typing import Dict, Optional
import asyncio
import os

from mind_swarm.core.logging import get_logger
from .agent_sandbox import AgentSandbox

logger = get_logger(__name__)


class SandboxManager:
    """Manages sandboxed execution environments for agents."""

    def __init__(self):
        self._sandboxes: Dict[str, AgentSandbox] = {}
        self._check_bubblewrap()

    def _check_bubblewrap(self):
        """Verify bubblewrap is installed and accessible."""
        result = os.system("which bwrap > /dev/null 2>&1")
        if result != 0:
            raise RuntimeError(
                "Bubblewrap (bwrap) not found. Please install it:\n"
                "  Ubuntu/Debian: sudo apt-get install bubblewrap\n"
                "  Fedora: sudo dnf install bubblewrap"
            )

    def get_sandbox(
        self,
        agent_id: str,
        subspace_name: str,
        subspace_path: Path,
        user_id: str
    ) -> AgentSandbox:
        """Get or create a sandbox for an agent."""
        key = f"{user_id}:{subspace_name}:{agent_id}"

        if key not in self._sandboxes:
            self._sandboxes[key] = AgentSandbox(
                agent_id=agent_id,
                subspace_name=subspace_name,
                subspace_path=subspace_path,
                user_id=user_id
            )
            logger.info(f"Created new sandbox for agent {agent_id}")

        return self._sandboxes[key]

    async def cleanup_sandbox(self, agent_id: str, user_id: str, subspace_name: str):
        """Clean up sandbox resources for an agent."""
        key = f"{user_id}:{subspace_name}:{agent_id}"
        if key in self._sandboxes:
            # Future: Any cleanup needed
            del self._sandboxes[key]
            logger.info(f"Cleaned up sandbox for agent {agent_id}")
```

### 1.3 Agent Sandbox Implementation

```python
# src/mind_swarm/sandbox/agent_sandbox.py
"""
Individual agent sandbox with Bubblewrap isolation.
"""

import asyncio
import json
import os
from pathlib import Path
from typing import Dict, List, Any, Optional

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class AgentSandbox:
    """Represents a sandboxed environment for an agent."""

    def __init__(
        self,
        agent_id: str,
        subspace_name: str,
        subspace_path: Path,
        user_id: str
    ):
        self.agent_id = agent_id
        self.subspace_name = subspace_name
        self.subspace_path = subspace_path
        self.user_id = user_id

        # Validate paths
        if not self.subspace_path.exists():
            raise ValueError(f"Subspace path does not exist: {self.subspace_path}")

        # Ensure critical directories exist
        self._ensure_directories()

    def _ensure_directories(self):
        """Ensure required directories exist in the subspace."""
        dirs_to_create = [
            self.subspace_path / "home" / self.agent_id,
            self.subspace_path / "work",
            self.subspace_path / "mail" / self.agent_id,
            self.subspace_path / "mail" / self.agent_id / "inbox",
            self.subspace_path / "mail" / self.agent_id / "outbox",
        ]

        for dir_path in dirs_to_create:
            dir_path.mkdir(parents=True, exist_ok=True)

    def _build_filesystem_layout(self, extra_binaries: List[str] = None) -> List[str]:
        """Build bubblewrap arguments for the filesystem layout."""
        args = []

        # Create tmpfs root
        args.extend(['--tmpfs', '/'])

        # Essential directories
        for dir_name in ['bin', 'usr', 'lib', 'lib64', 'home', 'work', 'shared', 'mail', 'tmp', 'dev', 'proc']:
            args.extend(['--dir', f'/{dir_name}'])

        # System binaries (read-only)
        base_binaries = ['/usr/bin/python3', '/bin/bash', '/bin/sh']
        if extra_binaries:
            base_binaries.extend(extra_binaries)

        for binary in base_binaries:
            if Path(binary).exists():
                args.extend(['--ro-bind', binary, f'/bin/{Path(binary).name}'])

        # System libraries (read-only)
        lib_dirs = ['/usr/lib', '/lib', '/lib64', '/usr/lib64']
        for lib_dir in lib_dirs:
            if Path(lib_dir).exists():
                args.extend(['--ro-bind', lib_dir, lib_dir])

        # Python dist-packages (read-only)
        python_paths = [
            '/usr/lib/python3/dist-packages',
            '/usr/local/lib/python3.10/dist-packages',
            '/usr/local/lib/python3.11/dist-packages',
            '/usr/local/lib/python3.12/dist-packages',
        ]
        for py_path in python_paths:
            if Path(py_path).exists():
                args.extend(['--ro-bind', py_path, py_path])

        # Agent's home directory (read-write)
        home_src = self.subspace_path / 'home' / self.agent_id
        home_dst = f'/home/{self.agent_id}'
        args.extend(['--bind', str(home_src), home_dst])

        # Work directory (read-write)
        work_src = self.subspace_path / 'work'
        args.extend(['--bind', str(work_src), '/work'])

        # Mailbox (read-write)
        mail_src = self.subspace_path / 'mail' / self.agent_id
        args.extend(['--bind', str(mail_src), '/mail'])

        # Shared resources (read-only) - if they exist
        runtime_path = Path(os.environ.get('RUNTIME_PATH', '/opt/mind-swarm-runtime'))
        if runtime_path.exists():
            knowledge_path = runtime_path / 'knowledge'
            if knowledge_path.exists():
                args.extend(['--ro-bind', str(knowledge_path), '/shared/knowledge'])

            tools_path = runtime_path / 'mbrain_modules' / 'tools'
            if tools_path.exists():
                args.extend(['--ro-bind', str(tools_path), '/shared/tools'])

        # Minimal /proc and /dev
        args.extend(['--proc', '/proc'])
        args.extend(['--dev', '/dev'])

        # Tmpfs for /tmp
        args.extend(['--tmpfs', '/tmp'])

        return args

    async def execute_tool(
        self,
        tool_module: str,
        tool_function: str,
        args: Dict[str, Any],
        timeout: int = 300,
        extra_binaries: List[str] = None,
        network: bool = False
    ) -> Dict[str, Any]:
        """Execute a tool within the sandbox.

        Args:
            tool_module: Python module containing the tool
            tool_function: Function name to execute
            args: Arguments to pass to the tool
            timeout: Execution timeout in seconds
            extra_binaries: Additional binaries to make available
            network: Whether to enable network access

        Returns:
            Tool execution result
        """
        # Build the Python command to execute the tool
        python_code = f"""
import sys
import json
import asyncio
from pathlib import Path

# Add tool path to Python path
sys.path.insert(0, '/shared/tools')

# Import and execute the tool
try:
    from {tool_module} import {tool_function}

    # Read arguments from stdin
    args = json.loads(sys.stdin.read())

    # Execute the tool
    if asyncio.iscoroutinefunction({tool_function}):
        result = asyncio.run({tool_function}(**args))
    else:
        result = {tool_function}(**args)

    # Return success result
    print(json.dumps({{"success": True, "result": result}}))
except Exception as e:
    # Return error result
    print(json.dumps({{"success": False, "error": str(e)}}))
"""

        # Build bubblewrap command
        bwrap_cmd = ['bwrap']

        # Add filesystem layout
        bwrap_cmd.extend(self._build_filesystem_layout(extra_binaries))

        # Security options
        security_args = [
            # Unshare namespaces
            '--unshare-user',
            '--unshare-pid',
            '--unshare-uts',
            '--unshare-ipc',
            '--unshare-cgroup',
        ]

        # Network isolation (unless explicitly enabled)
        if not network:
            security_args.append('--unshare-net')

        bwrap_cmd.extend(security_args)

        # Additional security
        bwrap_cmd.extend([
            '--new-session',
            '--cap-drop', 'ALL',
            '--hostname', self.agent_id,
            '--chdir', f'/home/{self.agent_id}',
            'python3', '-c', python_code
        ])

        # Set up environment
        sandbox_env = {
            'HOME': f'/home/{self.agent_id}',
            'USER': self.agent_id,
            'AGENT_ID': self.agent_id,
            'SUBSPACE': self.subspace_name,
            'PATH': '/bin:/usr/bin',
            'PYTHONUNBUFFERED': '1',
        }

        # Execute in sandbox
        try:
            proc = await asyncio.create_subprocess_exec(
                *bwrap_cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=sandbox_env
            )

            # Send arguments and get result
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(json.dumps(args).encode()),
                timeout=timeout
            )

            if proc.returncode != 0:
                logger.error(f"Sandbox execution failed: {stderr.decode()}")
                return {
                    "success": False,
                    "error": f"Sandbox execution failed: {stderr.decode()}"
                }

            # Parse result
            result = json.loads(stdout.decode())
            return result

        except asyncio.TimeoutError:
            proc.kill()
            return {
                "success": False,
                "error": f"Tool execution timed out after {timeout} seconds"
            }
        except Exception as e:
            logger.error(f"Sandbox execution error: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    async def execute_command(
        self,
        command: List[str],
        cwd: str = None,
        env: Dict[str, str] = None,
        timeout: int = 300,
        network: bool = False
    ) -> Dict[str, Any]:
        """Execute a command within the sandbox.

        Args:
            command: Command and arguments to execute
            cwd: Working directory (relative to sandbox root)
            env: Additional environment variables
            timeout: Execution timeout in seconds
            network: Whether to enable network access

        Returns:
            Command execution result with stdout, stderr, and return code
        """
        # Build bubblewrap command
        bwrap_cmd = ['bwrap']

        # Add filesystem layout
        bwrap_cmd.extend(self._build_filesystem_layout())

        # Security options
        if not network:
            bwrap_cmd.append('--unshare-net')

        bwrap_cmd.extend([
            '--unshare-user',
            '--unshare-pid',
            '--unshare-uts',
            '--unshare-ipc',
            '--unshare-cgroup',
            '--new-session',
            '--cap-drop', 'ALL',
            '--hostname', self.agent_id,
        ])

        # Set working directory
        if cwd:
            bwrap_cmd.extend(['--chdir', cwd])
        else:
            bwrap_cmd.extend(['--chdir', f'/home/{self.agent_id}'])

        # Add the command to execute
        bwrap_cmd.extend(command)

        # Set up environment
        sandbox_env = {
            'HOME': f'/home/{self.agent_id}',
            'USER': self.agent_id,
            'PATH': '/bin:/usr/bin',
        }
        if env:
            sandbox_env.update(env)

        # Execute
        try:
            proc = await asyncio.create_subprocess_exec(
                *bwrap_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=sandbox_env
            )

            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=timeout
            )

            return {
                "success": proc.returncode == 0,
                "stdout": stdout.decode(),
                "stderr": stderr.decode(),
                "returncode": proc.returncode
            }

        except asyncio.TimeoutError:
            proc.kill()
            return {
                "success": False,
                "error": f"Command timed out after {timeout} seconds",
                "returncode": -1
            }
```

### 1.4 Integration with Tool System

**Create**: `src/mind_swarm/tools/sandboxed_executor.py`

```python
"""
Sandboxed tool executor that routes all tool calls through Bubblewrap.
"""

from typing import Any, Dict, Optional
from pathlib import Path

from mind_swarm.sandbox import SandboxManager
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)

# Global sandbox manager instance
_sandbox_manager: Optional[SandboxManager] = None


def get_sandbox_manager() -> SandboxManager:
    """Get the global sandbox manager instance."""
    global _sandbox_manager
    if _sandbox_manager is None:
        _sandbox_manager = SandboxManager()
    return _sandbox_manager


async def execute_tool_sandboxed(
    agent_id: str,
    subspace_name: str,
    subspace_path: Path,
    user_id: str,
    tool_module: str,
    tool_function: str,
    args: Dict[str, Any],
    network: bool = False,
    extra_binaries: List[str] = None
) -> Any:
    """Execute a tool in the agent's sandbox.

    This is the main entry point for sandboxed tool execution.
    """
    manager = get_sandbox_manager()

    sandbox = manager.get_sandbox(
        agent_id=agent_id,
        subspace_name=subspace_name,
        subspace_path=subspace_path,
        user_id=user_id
    )

    result = await sandbox.execute_tool(
        tool_module=tool_module,
        tool_function=tool_function,
        args=args,
        network=network,
        extra_binaries=extra_binaries
    )

    if not result["success"]:
        raise RuntimeError(f"Tool execution failed: {result.get('error', 'Unknown error')}")

    return result["result"]
```

## Phase 2: Tool Migration (Week 1-2)

### 2.1 Tool Refactoring Strategy

All tools need to be refactored to work within the sandbox. Here's the pattern:

**Before** (accessing filesystem directly):
```python
async def clone_repository(mbrain: MBrainState, repo_url: str):
    path_manager = get_path_manager()
    subspace_path = path_manager.get_subspace_path(mbrain.subspace_name)
    work_path = subspace_path / "work"
    # ...
```

**After** (sandbox-aware):
```python
async def clone_repository(repo_url: str, folder_name: Optional[str] = None):
    """Clone a repository to /work directory.

    This tool runs in a sandbox where:
    - /work is the work directory
    - /home/{agent_id} is the home directory
    """
    work_path = Path("/work")
    # ... rest of implementation
```

### 2.2 Priority Tool List

Refactor in this order:

1. **Filesystem Tools** (Week 1)
   - `read_file`
   - `write_file`
   - `list_directory`
   - `create_directory`

2. **Git Tools** (Week 1)
   - `clone_repository`
   - `list_repositories`
   - `update_repository`
   - `repository_status`

3. **Execution Tools** (Week 2)
   - `run_command`
   - `run_python_script`

4. **Network Tools** (Week 2)
   - `fetch_url`
   - `download_file`

### 2.3 Tool Wrapper Pattern

Create a wrapper for each tool category:

```python
# mind_swarm_runtime/mbrain_modules/tools/sandboxed/git.py
"""Sandboxed versions of git tools."""

from pathlib import Path
from typing import Optional
import subprocess


async def clone_repository(repo_url: str, folder_name: Optional[str] = None) -> str:
    """Clone a git repository to /work.

    Sandbox provides:
    - /work: Work directory for repositories
    - /bin/git: Git command
    """
    work_path = Path("/work")

    if not folder_name:
        # Extract from URL
        folder_name = repo_url.rstrip('/').split('/')[-1]
        if folder_name.endswith('.git'):
            folder_name = folder_name[:-4]

    repo_path = work_path / folder_name

    if repo_path.exists():
        return f"Repository already exists at /work/{folder_name}"

    # Clone the repository
    result = subprocess.run(
        ["git", "clone", repo_url, str(repo_path)],
        cwd="/work",
        capture_output=True,
        text=True
    )

    if result.returncode == 0:
        file_count = sum(1 for _ in repo_path.rglob("*") if _.is_file())
        return f"Successfully cloned {repo_url} to /work/{folder_name} ({file_count} files)"
    else:
        return f"Failed to clone repository: {result.stderr}"
```

## Phase 3: Testing Strategy (Week 2)

### 3.1 Security Tests

Create comprehensive security tests:

```python
# tests/integration/test_sandbox_security.py
import pytest
from mind_swarm.sandbox import AgentSandbox


class TestSandboxSecurity:
    """Test that sandbox prevents unauthorized access."""

    @pytest.mark.asyncio
    async def test_cannot_access_system_paths(self, sandbox):
        """Verify system paths are inaccessible."""
        # Try to read /etc/passwd
        result = await sandbox.execute_command(
            ["cat", "/etc/passwd"]
        )
        assert not result["success"]
        assert "No such file" in result["stderr"]

    @pytest.mark.asyncio
    async def test_cannot_escape_sandbox(self, sandbox):
        """Verify sandbox escape is impossible."""
        # Try to access parent directories
        result = await sandbox.execute_command(
            ["ls", "/../../"]
        )
        # Should only see sandbox root
        assert "/home" in result["stdout"]
        assert "/etc" not in result["stdout"]

    @pytest.mark.asyncio
    async def test_network_isolation(self, sandbox):
        """Verify network is isolated by default."""
        result = await sandbox.execute_command(
            ["ping", "-c", "1", "8.8.8.8"]
        )
        assert not result["success"]
```

### 3.2 Functional Tests

Ensure tools work correctly in sandbox:

```python
# tests/integration/test_sandboxed_tools.py
class TestSandboxedTools:
    """Test tools work correctly in sandbox."""

    @pytest.mark.asyncio
    async def test_git_clone_in_sandbox(self, sandbox):
        """Test git operations work."""
        result = await sandbox.execute_tool(
            tool_module="git",
            tool_function="clone_repository",
            args={"repo_url": "https://github.com/example/test.git"},
            extra_binaries=["/usr/bin/git"],
            network=True  # Git needs network
        )
        assert result["success"]
        assert "Successfully cloned" in result["result"]
```

## Phase 4: Rollout Plan (Week 3)

### 4.1 Feature Flag

Add feature flag for gradual rollout:

```python
# src/mind_swarm/core/settings.py
class Settings:
    # ...
    sandbox_enabled: bool = Field(
        default=False,
        description="Enable Bubblewrap sandboxing for agents"
    )
    sandbox_enforcement: str = Field(
        default="logging",
        description="Sandbox enforcement mode: logging, permissive, strict"
    )
```

### 4.2 Rollout Stages

1. **Stage 1: Logging Mode**
   - Sandbox enabled but not enforced
   - Log what would be sandboxed
   - Identify any issues

2. **Stage 2: Permissive Mode**
   - Sandbox enabled for new tools
   - Old tools continue to work
   - Migration warnings shown

3. **Stage 3: Strict Mode**
   - All tools must use sandbox
   - No direct filesystem access
   - Full security enforcement

### 4.3 Migration Checklist

- [ ] Install bubblewrap on all systems
- [ ] Deploy sandbox manager service
- [ ] Migrate filesystem tools
- [ ] Migrate git tools
- [ ] Migrate execution tools
- [ ] Run security audit
- [ ] Enable logging mode
- [ ] Monitor for issues (1 week)
- [ ] Enable permissive mode
- [ ] Complete tool migration
- [ ] Enable strict mode
- [ ] Remove old tool code

## Phase 5: Documentation (Ongoing)

### 5.1 Developer Documentation

- How to write sandboxed tools
- Sandbox filesystem layout
- Security model explanation
- Troubleshooting guide

### 5.2 User Documentation

- What sandboxing means for agents
- Performance implications
- Security benefits
- Migration guide

## Success Metrics

1. **Security**: Zero sandbox escapes in testing
2. **Compatibility**: All existing tools work in sandbox
3. **Performance**: <5% overhead from sandboxing
4. **Reliability**: No increase in tool failures

## Risk Mitigation

1. **Rollback Plan**: Feature flag allows instant rollback
2. **Compatibility**: Permissive mode ensures gradual migration
3. **Testing**: Comprehensive test suite before production
4. **Monitoring**: Detailed logging of sandbox operations

## Timeline Summary

- **Week 1**: Foundation + Filesystem/Git tools
- **Week 2**: Remaining tools + Testing
- **Week 3**: Rollout + Documentation
- **Week 4**: Monitoring + Optimization

This plan ensures a smooth, secure transition to fully sandboxed agents with minimal disruption.
