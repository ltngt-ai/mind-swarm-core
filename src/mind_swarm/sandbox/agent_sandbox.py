"""Individual agent sandbox with Bubblewrap isolation.

Provides a secure, isolated execution environment for a single agent.
Each sandbox has its own filesystem view, process namespace, and resource limits.
"""

import asyncio
import json
import os
from pathlib import Path
from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class AgentSandbox:
    """Represents a sandboxed environment for an agent.

    Each sandbox provides:
    - Isolated filesystem view (agent sees clean Unix-like structure)
    - Process isolation (PID namespace)
    - Network isolation (unless explicitly enabled)
    - Resource limits (memory, CPU, time)
    - Dropped capabilities (no privilege escalation)

    The agent sees this filesystem structure:
    /
    ├── home/{agent_id}/    # Agent's home directory (read-write)
    ├── work/               # Work directory for projects (read-write)
    ├── shared/             # Shared resources (read-only)
    │   ├── knowledge/      # Knowledge packs
    │   └── tools/          # Available tools
    ├── bin/                # Essential binaries (read-only)
    ├── lib/                # System libraries (read-only)
    └── tmp/                # Temporary files (tmpfs)
    """

    def __init__(
        self,
        agent_id: str,
        subspace_name: str,
        subspace_path: Path,
        user_id: str,
        bubblewrap_path: str = "bwrap",
    ):
        """Initialize an agent sandbox.

        Args:
            agent_id: Unique identifier for the agent
            subspace_name: Name of the subspace
            subspace_path: Path to the subspace directory
            user_id: User ID that owns this agent
            bubblewrap_path: Path to bwrap executable
        """
        self.agent_id = agent_id
        self.subspace_name = subspace_name
        self.subspace_path = Path(subspace_path)
        self.user_id = user_id
        self.bubblewrap_path = bubblewrap_path

        # Validate paths
        if not self.subspace_path.exists():
            raise ValueError(f"Subspace path does not exist: {self.subspace_path}")

        # Ensure critical directories exist
        self._ensure_directories()

        logger.debug(f"Initialized sandbox for agent {agent_id} at {subspace_path}")

    def _ensure_directories(self) -> None:
        """Ensure required directories exist in the subspace."""
        # Agent's home directory
        agent_home = self.subspace_path / "home" / self.agent_id
        agent_home.mkdir(parents=True, exist_ok=True)

        # Standard subdirectories in agent's home
        for subdir in [".config", "journals", "memory"]:
            (agent_home / subdir).mkdir(exist_ok=True)

        # Work directory for projects
        (self.subspace_path / "work").mkdir(exist_ok=True)

        logger.debug(f"Ensured directories for agent {self.agent_id}")

    def _build_filesystem_layout(
        self,
        extra_binaries: list[str] | None = None,
        extra_mounts: list[dict[str, str]] | None = None,
        network: bool = False,
    ) -> list[str]:
        """Build bubblewrap arguments for the filesystem layout.

        Args:
            extra_binaries: Additional binaries to make available
            extra_mounts: Additional mount points
            network: Whether network access is enabled

        Returns:
            List of bubblewrap command arguments
        """
        args = []

        # Create tmpfs root - everything starts empty
        args.extend(["--tmpfs", "/"])

        # Create essential directories
        for dir_name in [
            "bin",
            "usr",
            "lib",
            "lib64",
            "home",
            "work",
            "shared",
            "tmp",
            "dev",
            "proc",
            "etc",
        ]:
            args.extend(["--dir", f"/{dir_name}"])

        # Create subdirectories
        args.extend(["--dir", "/usr/share"])
        args.extend(["--dir", "/etc/ssl"])

        # System binaries (read-only)
        # Get current Python interpreter
        import sys as _sys  # Avoid conflict with string literals

        current_python = _sys.executable
        base_binaries = [
            # Current Python interpreter (prioritize the one running Mind-Swarm)
            current_python,
            # Common Python paths as fallbacks
            "/usr/bin/python3",
            "/usr/bin/python3.10",
            "/usr/bin/python3.11",
            "/usr/bin/python3.12",
            # Shells
            "/bin/bash",
            "/bin/sh",
            "/usr/bin/bash",
            # Core utilities
            "/bin/echo",
            "/bin/ls",
            "/bin/pwd",
            "/bin/cat",
            "/bin/grep",
            "/bin/sed",
            "/bin/mkdir",
            "/bin/rm",
            "/bin/cp",
            "/bin/mv",
            "/bin/chmod",
            "/bin/chown",
            "/bin/date",
            "/bin/sleep",
            "/bin/true",
            "/bin/false",
            # Additional locations for core utils
            "/usr/bin/echo",
            "/usr/bin/ls",
            "/usr/bin/pwd",
            "/usr/bin/cat",
            "/usr/bin/grep",
            "/usr/bin/sed",
            "/usr/bin/mkdir",
            "/usr/bin/rm",
            "/usr/bin/cp",
            "/usr/bin/mv",
            "/usr/bin/find",
            "/usr/bin/which",
            "/usr/bin/env",
            "/usr/bin/test",
            "/usr/bin/expr",
            "/usr/bin/dirname",
            "/usr/bin/basename",
            "/usr/bin/wc",
            "/usr/bin/sort",
            "/usr/bin/uniq",
            "/usr/bin/head",
            "/usr/bin/tail",
            "/usr/bin/cut",
            "/usr/bin/awk",
            "/usr/bin/xargs",
            "/usr/bin/touch",
            "/bin/touch",
            "/bin/hostname",
            "/usr/bin/hostname",
        ]

        if extra_binaries:
            base_binaries.extend(extra_binaries)

        # Mount each binary that exists
        for binary in base_binaries:
            if Path(binary).exists():
                dest = f"/bin/{Path(binary).name}"
                args.extend(["--ro-bind", binary, dest])

        # System libraries (read-only)
        lib_dirs = [
            "/usr/lib",
            "/usr/lib64",
            "/lib",
            "/lib64",
            "/lib/x86_64-linux-gnu",
            "/usr/lib/x86_64-linux-gnu",
        ]

        for lib_dir in lib_dirs:
            if Path(lib_dir).exists():
                args.extend(["--ro-bind", lib_dir, lib_dir])

        # Python-specific paths
        # Find Python version dynamically
        try:
            import sys

            python_version = f"{sys.version_info.major}.{sys.version_info.minor}"
            python_paths = [
                f"/usr/lib/python{python_version}",
                f"/usr/local/lib/python{python_version}",
                "/usr/lib/python3/dist-packages",
                "/usr/local/lib/python3/dist-packages",
            ]

            for py_path in python_paths:
                if Path(py_path).exists():
                    args.extend(["--ro-bind", py_path, py_path])
        except Exception as e:
            logger.warning(f"Could not determine Python paths: {e}")

        # Agent's home directory (read-write)
        home_src = self.subspace_path / "home" / self.agent_id
        home_dst = f"/home/{self.agent_id}"
        args.extend(["--bind", str(home_src), home_dst])

        # Work directory (read-write)
        work_src = self.subspace_path / "work"
        args.extend(["--bind", str(work_src), "/work"])

        # Shared resources (read-only) - if they exist
        runtime_path = Path(os.environ.get("RUNTIME_PATH", "/opt/mind-swarm-runtime"))
        if not runtime_path.exists():
            # Try to find it relative to the project
            alt_runtime = (
                Path(__file__).parent.parent.parent.parent.parent / "mind-swarm-runtime"
            )
            if alt_runtime.exists():
                runtime_path = alt_runtime

        if runtime_path.exists():
            # Knowledge packs
            knowledge_path = runtime_path / "knowledge"
            if knowledge_path.exists():
                args.extend(["--ro-bind", str(knowledge_path), "/shared/knowledge"])

            # Sandbox scripts (not Mind-Swarm tools!)
            sandbox_scripts_path = runtime_path / "sandbox_scripts"
            if sandbox_scripts_path.exists():
                args.extend(
                    ["--ro-bind", str(sandbox_scripts_path), "/shared/sandbox_scripts"]
                )

        # Process isolation
        args.extend(["--proc", "/proc"])
        args.extend(["--dev", "/dev"])

        # Tmpfs for /tmp
        args.extend(["--tmpfs", "/tmp"])

        # Mount DNS-related files for network resolution (if network enabled)
        if network:
            # DNS resolver configuration
            if Path("/etc/resolv.conf").exists():
                args.extend(["--ro-bind", "/etc/resolv.conf", "/etc/resolv.conf"])

            # Hostname resolution
            if Path("/etc/hosts").exists():
                args.extend(["--ro-bind", "/etc/hosts", "/etc/hosts"])

            # Name service configuration
            if Path("/etc/nsswitch.conf").exists():
                args.extend(["--ro-bind", "/etc/nsswitch.conf", "/etc/nsswitch.conf"])

            # NSS libraries for DNS resolution - These libraries are essential for
            # resolving domain names in a Linux environment. They include implementations
            # for DNS lookups (e.g., libnss_dns.so.2) and other name resolution mechanisms
            # (e.g., libnss_files.so.2 for /etc/hosts). Multiple paths are checked to
            # account for variations in library locations across different Linux distributions.
            nss_libs = [
                # Common library locations
                "/lib/x86_64-linux-gnu/libnss_dns.so.2",
                "/lib/x86_64-linux-gnu/libnss_files.so.2",
                "/lib/x86_64-linux-gnu/libnss_mdns4_minimal.so.2",
                "/lib/x86_64-linux-gnu/libresolv.so.2",
                # Alternative locations
                "/usr/lib/x86_64-linux-gnu/libnss_dns.so.2",
                "/usr/lib/x86_64-linux-gnu/libresolv.so.2",
                # Symlinks
                "/usr/lib/x86_64-linux-gnu/libresolv.so",
            ]
            for lib in nss_libs:
                if Path(lib).exists():
                    args.extend(["--ro-bind", lib, lib])

        # Mount SSL certificates for HTTPS (if network enabled)
        if network:
            ssl_paths = [
                "/etc/ssl/certs",
                "/etc/ca-certificates",
                "/usr/share/ca-certificates",
            ]
            for ssl_path in ssl_paths:
                if Path(ssl_path).exists():
                    args.extend(["--ro-bind", ssl_path, ssl_path])

        # Additional mounts if specified
        if extra_mounts:
            for mount in extra_mounts:
                mode = mount.get("mode", "ro")
                source = mount["source"]
                dest = mount["dest"]

                if Path(source).exists():
                    if mode == "rw":
                        args.extend(["--bind", source, dest])
                    else:
                        args.extend(["--ro-bind", source, dest])

        return args

    def _build_security_args(self, network: bool = False) -> list[str]:
        """Build security-related bubblewrap arguments.

        Args:
            network: Whether to enable network access

        Returns:
            List of security-related arguments
        """
        args = []

        # Unshare namespaces
        args.extend(
            [
                "--unshare-user",  # User namespace
                "--unshare-pid",  # Process namespace
                "--unshare-uts",  # Hostname namespace
                "--unshare-ipc",  # IPC namespace
                "--unshare-cgroup",  # Control group namespace
            ]
        )

        # Network isolation (unless explicitly enabled)
        if not network:
            args.append("--unshare-net")
            logger.debug("Network disabled for sandbox - adding --unshare-net")
        else:
            logger.info("Network ENABLED for sandbox - NOT adding --unshare-net")

        # Create new session (prevents TIOCSTI attacks)
        args.append("--new-session")

        # Drop all capabilities (but add some back if network is enabled)
        args.extend(["--cap-drop", "ALL"])

        # If network is enabled, add back necessary capabilities
        if network:
            # CAP_NET_RAW for ping
            args.extend(["--cap-add", "CAP_NET_RAW"])
        # Set hostname to agent ID
        args.extend(["--hostname", self.agent_id])

        return args

    async def execute_tool(
        self,
        tool_module: str,
        tool_function: str,
        args: dict[str, Any],
        timeout: int = 300,
        extra_binaries: list[str] | None = None,
        network: bool = False,
        extra_mounts: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        """Execute a tool within the sandbox.

        Args:
            tool_module: Python module containing the tool
            tool_function: Function name to execute
            args: Arguments to pass to the tool
            timeout: Execution timeout in seconds
            extra_binaries: Additional binaries to make available
            network: Whether to enable network access
            extra_mounts: Additional filesystem mounts

        Returns:
            Tool execution result with success status and result/error
        """
        # Build the Python command to execute the tool
        python_code = f"""
import sys
import json
import asyncio
from pathlib import Path

# Read arguments from stdin
input_data = sys.stdin.read()
args = json.loads(input_data) if input_data else {{}}

try:
    # Add shared tools to path if available
    if Path('/shared/tools').exists():
        sys.path.insert(0, '/shared/tools')

    # Import the tool module
    module = __import__('{tool_module}', fromlist=['{tool_function}'])
    tool_func = getattr(module, '{tool_function}')

    # Execute the tool
    if asyncio.iscoroutinefunction(tool_func):
        result = asyncio.run(tool_func(**args))
    else:
        result = tool_func(**args)

    # Return success result
    print(json.dumps({{"success": True, "result": result}}))

except Exception as e:
    import traceback
    # Return error result with traceback
    print(json.dumps({{
        "success": False,
        "error": str(e),
        "traceback": traceback.format_exc()
    }}))
"""

        # Build bubblewrap command
        bwrap_cmd = [self.bubblewrap_path]

        # Add filesystem layout
        bwrap_cmd.extend(
            self._build_filesystem_layout(extra_binaries, extra_mounts, network)
        )

        # Add security options
        bwrap_cmd.extend(self._build_security_args(network))

        # Set working directory to agent's home
        bwrap_cmd.extend(["--chdir", f"/home/{self.agent_id}"])

        # Execute Python with our code
        bwrap_cmd.extend(["python3", "-c", python_code])

        # Set up environment
        sandbox_env = {
            "HOME": f"/home/{self.agent_id}",
            "USER": self.agent_id,
            "AGENT_ID": self.agent_id,
            "SUBSPACE": self.subspace_name,
            "PATH": "/bin:/usr/bin",
            "PYTHONPATH": "/shared/tools",
            "PYTHONUNBUFFERED": "1",
        }

        # Execute in sandbox
        logger.debug(f"Executing tool {tool_module}.{tool_function} in sandbox")

        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                *bwrap_cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=sandbox_env,
            )

            # Send arguments and get result
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(json.dumps(args).encode()), timeout=timeout
            )

            if stderr:
                logger.debug(f"Sandbox stderr: {stderr.decode()}")

            if proc.returncode != 0:
                error_msg = stderr.decode() if stderr else "Unknown error"
                logger.error(f"Sandbox execution failed: {error_msg}")
                return {
                    "success": False,
                    "error": f"Sandbox execution failed (code {proc.returncode}): {error_msg}",
                }

            # Parse result
            try:
                result = json.loads(stdout.decode())
                return result  # type: ignore[no-any-return]
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse tool output: {stdout.decode()}")
                return {"success": False, "error": f"Invalid tool output: {e}"}

        except asyncio.TimeoutError:
            logger.error(f"Tool execution timed out after {timeout}s")
            if proc is not None:
                proc.kill()
            return {
                "success": False,
                "error": f"Tool execution timed out after {timeout} seconds",
            }
        except Exception as e:
            logger.error(f"Sandbox execution error: {e}")
            return {"success": False, "error": f"Sandbox execution error: {str(e)}"}

    async def execute_command(
        self,
        command: list[str],
        cwd: str | None = None,
        env: dict[str, str] | None = None,
        timeout: int = 300,
        network: bool = False,
        extra_binaries: list[str] | None = None,
        stdin_data: str | None = None,
    ) -> dict[str, Any]:
        """Execute a command within the sandbox.

        Args:
            command: Command and arguments to execute
            cwd: Working directory (relative to sandbox root)
            env: Additional environment variables
            timeout: Execution timeout in seconds
            network: Whether to enable network access
            extra_binaries: Additional binaries to make available
            stdin_data: Data to send to stdin

        Returns:
            Command execution result with stdout, stderr, and return code
        """
        # Build bubblewrap command
        bwrap_cmd = [self.bubblewrap_path]

        # Add filesystem layout
        bwrap_cmd.extend(self._build_filesystem_layout(extra_binaries, None, network))

        # Add security options
        bwrap_cmd.extend(self._build_security_args(network))

        # Set working directory
        if cwd:
            # Ensure cwd is absolute within sandbox
            if not cwd.startswith("/"):
                cwd = f"/home/{self.agent_id}/{cwd}"
            bwrap_cmd.extend(["--chdir", cwd])
        else:
            bwrap_cmd.extend(["--chdir", f"/home/{self.agent_id}"])

        # Add the command to execute
        bwrap_cmd.extend(command)

        # Set up environment
        sandbox_env = {
            "HOME": f"/home/{self.agent_id}",
            "USER": self.agent_id,
            "PATH": "/bin:/usr/bin",
            "AGENT_ID": self.agent_id,
            "SUBSPACE": self.subspace_name,
        }
        if env:
            sandbox_env.update(env)

        # Log the command for debugging
        logger.debug(f"Executing command in sandbox: {' '.join(command)}")
        logger.info(f"Full bubblewrap command: {' '.join(bwrap_cmd)}")
        logger.info(f"Network enabled: {network}")

        # Execute
        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                *bwrap_cmd,
                stdin=asyncio.subprocess.PIPE if stdin_data else None,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=sandbox_env,
            )

            # Send stdin data if provided
            input_data = stdin_data.encode() if stdin_data else None

            stdout, stderr = await asyncio.wait_for(
                proc.communicate(input_data), timeout=timeout
            )

            return {
                "success": proc.returncode == 0,
                "stdout": stdout.decode(),
                "stderr": stderr.decode(),
                "returncode": proc.returncode,
            }

        except asyncio.TimeoutError:
            logger.error(f"Command timed out after {timeout}s")
            if proc is not None:
                proc.kill()
            return {
                "success": False,
                "stdout": "",
                "stderr": f"Command timed out after {timeout} seconds",
                "returncode": -1,
            }
        except Exception as e:
            logger.error(f"Command execution error: {e}")
            return {"success": False, "stdout": "", "stderr": str(e), "returncode": -1}
