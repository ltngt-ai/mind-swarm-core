"""Sandboxed tool executor that routes all tool calls through Bubblewrap.

This module provides the integration between the Mind-Swarm tool system and
the sandboxing infrastructure. All tool executions are routed through secure
sandboxes to ensure agent isolation.
"""

from pathlib import Path
from typing import Any

from mind_swarm.core.logging import get_logger
from mind_swarm.sandbox import SandboxManager

logger = get_logger(__name__)

# Global sandbox manager instance
_sandbox_manager: SandboxManager | None = None


def get_sandbox_manager() -> SandboxManager:
    """Get the global sandbox manager instance.

    Returns:
        The singleton SandboxManager instance
    """
    global _sandbox_manager
    if _sandbox_manager is None:
        from mind_swarm.sandbox.sandbox_manager import (
            get_sandbox_manager as get_manager,
        )

        _sandbox_manager = get_manager()
    return _sandbox_manager


async def execute_tool_sandboxed(
    agent_id: str,
    subspace_name: str,
    subspace_path: Path,
    user_id: str,
    tool_module: str,
    tool_function: str,
    args: dict[str, Any],
    network: bool = False,
    extra_binaries: list[str] | None = None,
    extra_mounts: list[dict[str, str]] | None = None,
    timeout: int = 300,
) -> Any:
    """Execute a tool in the agent's sandbox.

    This is the main entry point for sandboxed tool execution. It ensures
    that all tool calls are properly isolated within the agent's sandbox.

    Args:
        agent_id: Unique identifier for the agent
        subspace_name: Name of the subspace
        subspace_path: Path to the subspace directory
        user_id: User ID that owns this agent
        tool_module: Python module containing the tool
        tool_function: Function name to execute
        args: Arguments to pass to the tool
        network: Whether to enable network access
        extra_binaries: Additional binaries to make available
        extra_mounts: Additional filesystem mounts
        timeout: Execution timeout in seconds

    Returns:
        The tool's return value

    Raises:
        RuntimeError: If tool execution fails
        ValueError: If parameters are invalid
    """
    # Validate inputs
    if not agent_id or not subspace_name or not user_id:
        raise ValueError("agent_id, subspace_name, and user_id are required")

    if not tool_module or not tool_function:
        raise ValueError("tool_module and tool_function are required")

    # Get sandbox manager
    manager = get_sandbox_manager()

    # Get or create sandbox for this agent
    try:
        sandbox = manager.get_sandbox(
            agent_id=agent_id,
            subspace_name=subspace_name,
            subspace_path=subspace_path,
            user_id=user_id,
        )
    except Exception as e:
        logger.error(f"Failed to get sandbox for agent {agent_id}: {e}")
        raise RuntimeError(f"Sandbox creation failed: {e}") from e

    # Log tool execution
    logger.info(
        f"Executing tool {tool_module}.{tool_function} for agent {agent_id} "
        f"in sandbox (network={network})"
    )

    # Execute tool in sandbox
    try:
        result = await sandbox.execute_tool(
            tool_module=tool_module,
            tool_function=tool_function,
            args=args,
            network=network,
            extra_binaries=extra_binaries,
            extra_mounts=extra_mounts,
            timeout=timeout,
        )
    except Exception as e:
        logger.error(f"Tool execution failed: {e}")
        raise RuntimeError(f"Tool execution failed: {e}") from e

    # Check result
    if not isinstance(result, dict):
        raise RuntimeError(f"Invalid tool result type: {type(result)}")

    if not result.get("success", False):
        error = result.get("error", "Unknown error")
        traceback = result.get("traceback", "")

        logger.error(f"Tool {tool_module}.{tool_function} failed: {error}")
        if traceback:
            logger.debug(f"Traceback:\n{traceback}")

        raise RuntimeError(f"Tool execution failed: {error}")

    # Return the tool's result
    return result.get("result")


async def execute_command_sandboxed(
    agent_id: str,
    subspace_name: str,
    subspace_path: Path,
    user_id: str,
    command: list[str],
    cwd: str | None = None,
    env: dict[str, str] | None = None,
    timeout: int = 300,
    network: bool = False,
    extra_binaries: list[str] | None = None,
    stdin_data: str | None = None,
) -> dict[str, Any]:
    """Execute a command in the agent's sandbox.

    This allows agents to run shell commands within their isolated environment.

    Args:
        agent_id: Unique identifier for the agent
        subspace_name: Name of the subspace
        subspace_path: Path to the subspace directory
        user_id: User ID that owns this agent
        command: Command and arguments to execute
        cwd: Working directory (relative to sandbox root)
        env: Additional environment variables
        timeout: Execution timeout in seconds
        network: Whether to enable network access
        extra_binaries: Additional binaries to make available
        stdin_data: Data to send to stdin

    Returns:
        Dict with success, stdout, stderr, and returncode

    Raises:
        RuntimeError: If command execution fails
        ValueError: If parameters are invalid
    """
    # Validate inputs
    if not agent_id or not subspace_name or not user_id:
        raise ValueError("agent_id, subspace_name, and user_id are required")

    if not command or not isinstance(command, list):
        raise ValueError("command must be a non-empty list")

    # Get sandbox manager
    manager = get_sandbox_manager()

    # Get or create sandbox for this agent
    try:
        sandbox = manager.get_sandbox(
            agent_id=agent_id,
            subspace_name=subspace_name,
            subspace_path=subspace_path,
            user_id=user_id,
        )
    except Exception as e:
        logger.error(f"Failed to get sandbox for agent {agent_id}: {e}")
        raise RuntimeError(f"Sandbox creation failed: {e}") from e

    # Log command execution
    logger.info(
        f"Executing command '{' '.join(command)}' for agent {agent_id} "
        f"in sandbox (network={network})"
    )

    # Execute command in sandbox
    try:
        result = await sandbox.execute_command(
            command=command,
            cwd=cwd,
            env=env,
            timeout=timeout,
            network=network,
            extra_binaries=extra_binaries,
            stdin_data=stdin_data,
        )

        return result

    except Exception as e:
        logger.error(f"Command execution failed: {e}")
        raise RuntimeError(f"Command execution failed: {e}") from e


# Tool execution modes
class ToolExecutionMode:
    """Enum-like class for tool execution modes."""

    DIRECT = "direct"  # Direct execution (no sandbox) - DEPRECATED
    LOGGING = "logging"  # Log what would be sandboxed
    PERMISSIVE = "permissive"  # Sandbox if possible, fall back to direct
    STRICT = "strict"  # Always sandbox, fail if not possible


async def execute_tool_with_mode(
    mode: str,
    agent_id: str,
    subspace_name: str,
    subspace_path: Path,
    user_id: str,
    tool_module: str,
    tool_function: str,
    args: dict[str, Any],
    **kwargs: Any,
) -> Any:
    """Execute a tool with the specified execution mode.

    This function supports gradual migration to sandboxed execution.

    Args:
        mode: Execution mode (logging, permissive, strict)
        agent_id: Agent identifier
        subspace_name: Subspace name
        subspace_path: Subspace path
        user_id: User identifier
        tool_module: Tool module name
        tool_function: Tool function name
        args: Tool arguments
        **kwargs: Additional arguments for sandboxed execution

    Returns:
        Tool execution result
    """
    if mode == ToolExecutionMode.LOGGING:
        # Log what would happen but execute directly
        logger.info(
            f"[SANDBOX LOGGING] Would execute {tool_module}.{tool_function} "
            f"in sandbox for agent {agent_id}"
        )
        # Fall through to direct execution
        # In real implementation, would import and call the tool directly
        raise NotImplementedError("Direct tool execution not implemented")

    elif mode == ToolExecutionMode.PERMISSIVE:
        # Try sandbox, fall back to direct
        try:
            return await execute_tool_sandboxed(
                agent_id=agent_id,
                subspace_name=subspace_name,
                subspace_path=subspace_path,
                user_id=user_id,
                tool_module=tool_module,
                tool_function=tool_function,
                args=args,
                **kwargs,
            )
        except Exception as e:
            logger.warning(f"Sandbox execution failed, falling back to direct: {e}")
            # Fall back to direct execution
            raise NotImplementedError("Direct tool execution not implemented") from e

    elif mode == ToolExecutionMode.STRICT:
        # Always use sandbox
        return await execute_tool_sandboxed(
            agent_id=agent_id,
            subspace_name=subspace_name,
            subspace_path=subspace_path,
            user_id=user_id,
            tool_module=tool_module,
            tool_function=tool_function,
            args=args,
            **kwargs,
        )

    else:
        raise ValueError(f"Invalid execution mode: {mode}")
