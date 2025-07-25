# Agent Sandboxing Architecture Proposal

## Overview

This document proposes using Bubblewrap for comprehensive OS-level sandboxing of Mind-Swarm agents to prevent security violations like the recent system subspace access issue.

## Why Bubblewrap?

After comparing chroot and Bubblewrap:

1. **Unprivileged Operation**: No root required, runs as regular user
2. **Escape Prevention**: Uses `PR_SET_NO_NEW_PRIVS` to prevent privilege escalation
3. **Namespace Isolation**: User, PID, network, mount, UTS namespaces
4. **Fine-grained Control**: Selective bind-mounting of resources
5. **Production-Tested**: Used by Flatpak and other security-critical projects

## Proposed Architecture

### 1. Agent Sandbox Manager

```python
class AgentSandboxManager:
    """Manages sandboxed execution environments for agents."""

    def create_sandbox(self, agent_id: str, subspace_name: str, user_id: str) -> AgentSandbox:
        """Create a new sandbox for an agent."""
        # Each agent gets its own isolated environment

    def execute_tool(self, sandbox: AgentSandbox, tool_name: str, args: dict) -> Any:
        """Execute a tool within the agent's sandbox."""
        # All tool execution happens inside the sandbox
```

### 2. Sandbox Filesystem Layout

Each agent sees a familiar Unix-like filesystem structure:

```
/                           # Root (tmpfs)
├── bin/                    # Essential binaries (read-only)
│   ├── python3
│   ├── git
│   └── bash
├── usr/                    # System libraries (read-only)
│   └── lib/
├── home/                   # Agent's home directory
│   └── mayor/              # Named after the agent (read-write)
│       ├── .config/
│       ├── journals/
│       └── memory/
├── work/                   # Work directory for projects (read-write)
│   ├── tiny_imageformat/   # Example cloned repo
│   └── other-project/
├── shared/                 # Shared read-only resources
│   ├── knowledge/          # Knowledge packs
│   └── tools/             # Available tools
└── tmp/                    # Temporary files (tmpfs)
```

### 3. Sandbox Configuration

```yaml
sandbox_config:
  # Filesystem layout for mayor agent
  filesystem:
    # Root is tmpfs - nothing persists here
    root:
      type: tmpfs

    # System binaries (read-only)
    mounts:
      - source: /usr/bin/python3
        dest: /bin/python3
        mode: ro
      - source: /usr/bin/git
        dest: /bin/git
        mode: ro
      - source: /bin/bash
        dest: /bin/bash
        mode: ro

      # System libraries (read-only)
      - source: /usr/lib
        dest: /usr/lib
        mode: ro
      - source: /lib
        dest: /lib
        mode: ro
      - source: /lib64
        dest: /lib64
        mode: ro

      # Agent's home directory (read-write)
      - source: /home/{user}/mind-swarm-{user}/subspaces/{subspace}/home/{agent_id}
        dest: /home/{agent_id}
        mode: rw

      # Work directory (read-write)
      - source: /home/{user}/mind-swarm-{user}/subspaces/{subspace}/work
        dest: /work
        mode: rw


      # Shared resources (read-only)
      - source: {runtime_path}/knowledge
        dest: /shared/knowledge
        mode: ro
      - source: {runtime_path}/tools
        dest: /shared/tools
        mode: ro

    # Hidden/Invisible paths
    hidden:
      - /proc/1/root  # Hide host root
      - /sys          # Hide sysfs
      - /run          # Hide runtime state

    # Temporary filesystem
    tmpfs:
      - path: /tmp
        size: 100M
      - path: /dev/shm
        size: 50M

  # Network isolation
  network:
    enabled: false  # Most agents don't need network

  # Resource limits
  limits:
    memory: 512M
    cpu: 1.0
    time: 3600  # 1 hour max
```

### 3. Tool Execution Flow

```python
async def execute_tool_sandboxed(agent: Agent, tool_name: str, args: dict):
    """Execute a tool in the agent's sandbox."""

    # 1. Get agent's sandbox
    sandbox = sandbox_manager.get_or_create_sandbox(
        agent_id=agent.id,
        subspace_name=agent.subspace_name,
        user_id=agent.user_id
    )

    # 2. Prepare tool execution environment
    tool_env = {
        'WORKSPACE': '/workspace',  # Agent only sees this path
        'AGENT_ID': agent.id,
        'SUBSPACE': agent.subspace_name,
    }

    # 3. Execute tool in sandbox
    result = await sandbox.execute(
        command=['python3', '-m', 'mind_swarm.tools', tool_name],
        args=args,
        env=tool_env,
        timeout=300  # 5 minute timeout
    )

    return result
```

### 4. Sandbox Implementation

```python
class AgentSandbox:
    """Represents a sandboxed environment for an agent."""

    def __init__(self, agent_id: str, subspace_path: Path, user_id: str):
        self.agent_id = agent_id
        self.subspace_path = subspace_path
        self.user_id = user_id

    def _build_filesystem_layout(self) -> list[str]:
        """Build bubblewrap arguments for the filesystem layout."""
        args = []

        # Create tmpfs root
        args.extend(['--tmpfs', '/'])

        # Essential directories
        args.extend(['--dir', '/bin'])
        args.extend(['--dir', '/usr'])
        args.extend(['--dir', '/home'])
        args.extend(['--dir', '/work'])
        args.extend(['--dir', '/shared'])
        args.extend(['--dir', '/mail'])

        # System binaries (read-only)
        args.extend(['--ro-bind', '/usr/bin/python3', '/bin/python3'])
        args.extend(['--ro-bind', '/usr/bin/git', '/bin/git'])
        args.extend(['--ro-bind', '/bin/bash', '/bin/bash'])

        # System libraries (read-only)
        args.extend(['--ro-bind', '/usr/lib', '/usr/lib'])
        args.extend(['--ro-bind', '/lib', '/lib'])
        args.extend(['--ro-bind', '/lib64', '/lib64'])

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
        if (runtime_path / 'knowledge').exists():
            args.extend(['--ro-bind', str(runtime_path / 'knowledge'), '/shared/knowledge'])
        if (runtime_path / 'tools').exists():
            args.extend(['--ro-bind', str(runtime_path / 'tools'), '/shared/tools'])

        # Minimal /proc and /dev
        args.extend(['--proc', '/proc'])
        args.extend(['--dev', '/dev'])

        # Tmpfs for /tmp
        args.extend(['--tmpfs', '/tmp'])

        # Hide sensitive paths
        args.extend(['--remount-ro', '/proc/sys'])

        return args

    async def execute(self, command: list[str], args: dict, env: dict, timeout: int):
        """Execute a command in the sandbox."""

        # Build bubblewrap command
        bwrap_cmd = ['bwrap']

        # Add filesystem layout
        bwrap_cmd.extend(self._build_filesystem_layout())

        # Security options
        bwrap_cmd.extend([
            # Unshare all namespaces
            '--unshare-all',
            '--new-session',

            # Drop all capabilities
            '--cap-drop', 'ALL',

            # Set hostname to agent name
            '--hostname', self.agent_id,

            # Set working directory to agent's home
            '--chdir', f'/home/{self.agent_id}',

            # Execute the command
            *command
        ])

        # Set up environment
        sandbox_env = {
            'HOME': f'/home/{self.agent_id}',
            'USER': self.agent_id,
            'PATH': '/bin:/usr/bin',
            'AGENT_ID': self.agent_id,
            **env  # Allow additional env vars
        }

        # Run with timeout
        proc = await asyncio.create_subprocess_exec(
            *bwrap_cmd,
            env=sandbox_env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )

        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(json.dumps(args).encode()),
                timeout=timeout
            )
            return json.loads(stdout.decode())
        except asyncio.TimeoutError:
            proc.kill()
            raise RuntimeError(f"Tool execution timed out after {timeout}s")
```

## Security Benefits

1. **Complete Isolation**: Agents cannot access anything outside their subspace
2. **No Escape Routes**: PR_SET_NO_NEW_PRIVS prevents privilege escalation
3. **Resource Limits**: Memory, CPU, and time limits prevent DoS
4. **Network Isolation**: Agents have no network unless explicitly granted
5. **Clean Environment**: Each execution starts fresh, no persistence

## Migration Path

### Phase 1: Tool Sandboxing
- Start with git tools and filesystem tools
- Tools see only relative paths within /workspace
- No direct path_manager access

### Phase 2: Command Execution
- When agents need to run commands, they run in sandbox
- Controlled access to specific binaries only

### Phase 3: Network Access
- Selective network access for specific agents
- Firewall rules within namespace

## Tool Changes Required

### Git Tool Example

Before (current insecure version):
```python
async def clone_repository(mbrain: MBrainState, repo_url: str):
    # Direct filesystem access - INSECURE!
    path_manager = get_path_manager()
    subspace_path = path_manager.get_subspace_path(mbrain.subspace_name)
    work_path = subspace_path / "work"
    # ... clone to work_path
```

After (sandboxed version):
```python
async def clone_repository(repo_url: str, folder_name: str = None):
    """Clone a git repository.

    The agent sees:
    - /work as their work directory
    - /home/mayor as their home directory
    """
    # Simple and clean - just use the paths directly
    work_path = Path("/work")

    # Determine folder name
    if not folder_name:
        folder_name = extract_repo_name(repo_url)

    repo_path = work_path / folder_name

    # Clone using git command
    result = subprocess.run(
        ["git", "clone", repo_url, str(repo_path)],
        cwd="/work",
        capture_output=True,
        text=True
    )

    if result.returncode == 0:
        return f"Successfully cloned {repo_url} to /work/{folder_name}"
    else:
        return f"Failed to clone: {result.stderr}"
```

### File Operations Example

```python
async def read_file(path: str):
    """Read a file from the agent's environment.

    Valid paths:
    - /home/mayor/config.json - agent's config
    - /work/project/README.md - project file
    - /shared/knowledge/python.md - knowledge pack
    """
    file_path = Path(path)

    # Sandbox ensures this can't escape allowed paths
    if not file_path.exists():
        return f"File not found: {path}"

    # Read-only paths are enforced by sandbox
    if file_path.is_relative_to("/shared"):
        # This is fine - sandbox makes it read-only
        pass

    return file_path.read_text()
```

### What Agents See

From the agent's perspective:
```bash
$ pwd
/home/mayor

$ ls -la /
drwxr-xr-x   home/
drwxr-xr-x   work/
drwxr-xr-x   shared/
drwxr-xr-x   bin/
drwxr-xr-x   usr/
drwxrwxrwt   tmp/

$ ls /work/
tiny_imageformat/
another-project/

$ ls /home/mayor/
.config/
journals/
memory/
notes.txt

$ ls /shared/
knowledge/
tools/

# This would fail - no access outside sandbox
$ ls /etc/passwd
ls: cannot access '/etc/passwd': No such file or directory
```

## Configuration Example

```yaml
# Agent type configuration
mayor:
  sandbox:
    mounts:
      - source: runtime_tools
        dest: /tools
        mode: ro
    binaries:
      - /usr/bin/git
      - /usr/bin/python3
    network: false
    limits:
      memory: 1G
      time: 3600
```

## Visibility and Access Control

### Making Paths Read-Only or Invisible

Bubblewrap provides several mechanisms for controlling visibility:

1. **Read-Only Mounts**: Use `--ro-bind` instead of `--bind`
   ```bash
   --ro-bind /usr/lib /usr/lib  # Libraries are read-only
   --bind /work /work            # Work directory is read-write
   ```

2. **Completely Hidden**: Simply don't mount it
   - If you don't bind-mount something, it doesn't exist in the sandbox
   - No `/etc`, `/var`, `/opt` unless explicitly mounted

3. **Empty Directories**: Use `--dir` to create empty directories
   ```bash
   --dir /etc  # Creates empty /etc, hiding the real one
   ```

4. **Filtered Views**: Mount only specific files
   ```bash
   --ro-bind /etc/resolv.conf /etc/resolv.conf  # Only this file visible
   ```

### Future Enhancements

1. **Per-Agent Permissions**: Different agents see different things
   ```yaml
   researcher_agent:
     mounts:
       - source: /data/datasets
         dest: /datasets
         mode: ro

   executor_agent:
     mounts:
       - source: /usr/bin/make
         dest: /bin/make
         mode: ro
   ```

2. **Shared Workspace**: Agents could share specific directories
   ```yaml
   shared_workspace:
     - source: /subspace/shared/documents
       dest: /shared/documents
       mode: rw
       agents: [mayor, researcher]
   ```

3. **Progressive Permissions**: Start minimal, add as needed
   - Base: Only Python and basic tools
   - +Git: Add git binary and network for cloning
   - +Compile: Add gcc, make for building
   - +Network: Enable network namespace

## Immediate Actions

1. **Install bubblewrap**: Add to system requirements
2. **Create sandbox manager**: New service in core
3. **Refactor tools**: Remove all path_manager usage
4. **Update tool execution**: Route through sandbox
5. **Test thoroughly**: Security audit each tool

## Conclusion

Bubblewrap provides production-tested, unprivileged sandboxing that completely prevents the security violations we're seeing. By implementing this architecture, agents will be truly isolated within their subspaces with no ability to access system paths or escape their boundaries.
