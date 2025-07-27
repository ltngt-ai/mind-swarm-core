"""M-Brain lifecycle utility functions and integration helpers.

This module provides utility functions for integrating M-Brain lifecycle management
with the existing agent system and services.
"""

import asyncio
from typing import Any

from mind_swarm.core.logging import get_logger

from .mbrain_executor import MBrainExecutor
from .mbrain_lifecycle import (
    MBrainLifecycleContext,
    MBrainLifecycleState,
    get_lifecycle_manager,
)
from .mbrain_registry import MBrainConfig

logger = get_logger(__name__)


class MBrainLifecycleError(Exception):
    """Exception raised during M-Brain lifecycle operations."""

    pass


async def create_and_setup_mbrain(
    agent_id: str,
    subspace_name: str,
    agent_email: str,
    agent_config: dict[str, Any],
    mbrain_config: MBrainConfig,
    agent_home_path: str,
    mail_content: dict[str, Any] | None = None,
    priority: int = 1,
) -> MBrainLifecycleContext:
    """Create and fully set up an M-Brain agent with lifecycle management.

    Args:
        agent_id: Unique identifier for the agent
        subspace_name: Subspace the agent belongs to
        agent_email: Agent's email address
        agent_config: Agent configuration dictionary
        mbrain_config: M-Brain specific configuration
        agent_home_path: Path to agent's home directory
        mail_content: Optional mail content for context
        priority: Priority level for executor allocation

    Returns:
        MBrainLifecycleContext for the created and set up agent

    Raises:
        MBrainLifecycleError: If creation or setup fails
    """
    try:
        # Create lifecycle context
        manager = get_lifecycle_manager()
        context = await manager.create_agent(
            agent_id=agent_id,
            subspace_name=subspace_name,
            agent_email=agent_email,
            agent_home_path=agent_home_path,
            priority=priority,
        )

        # Create and set up MBrainExecutor
        executor = MBrainExecutor(mbrain_config)

        await executor.setup(
            subspace_name=subspace_name,
            agent_id=agent_id,
            agent_email=agent_email,
            agent_config=agent_config,
            mail_content=mail_content,
        )

        # Associate executor with lifecycle context
        context.executor_instance = executor

        logger.info(f"Successfully created and set up M-Brain agent: {agent_id}")
        return context

    except Exception as e:
        logger.error(f"Failed to create and set up M-Brain agent {agent_id}: {e}")

        # Clean up if agent was created but setup failed
        try:
            if agent_id in manager._contexts:
                await manager.destroy_agent(agent_id, save_state=False)
        except Exception as cleanup_error:
            logger.warning(f"Failed to clean up after failed setup: {cleanup_error}")

        raise MBrainLifecycleError(f"Failed to create M-Brain agent: {e}") from e


async def wake_and_execute_mbrain(
    agent_id: str,
    executor_instance: MBrainExecutor | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, Any]:
    """Wake an M-Brain agent and execute it with optional timeout.

    Args:
        agent_id: Agent to wake and execute
        executor_instance: Optional executor to use (if not already associated)
        timeout_seconds: Optional timeout for execution

    Returns:
        Execution result dictionary

    Raises:
        MBrainLifecycleError: If wake or execution fails
        asyncio.TimeoutError: If execution times out
    """
    try:
        manager = get_lifecycle_manager()

        # If no executor provided and agent doesn't have one, create a new one
        context = manager.get_agent_context(agent_id)
        if not context:
            raise MBrainLifecycleError(
                f"Agent {agent_id} not found in lifecycle manager"
            )

        if not executor_instance and not context.executor_instance:
            # Need to recreate the executor - this is a temporary workaround
            # until we have proper executor pooling (GitHub issue #83)
            logger.info(f"Recreating executor for agent {agent_id}")

            # Get agent info from AgentManager to recreate executor
            from mind_swarm.services.agents.agent_manager import get_agent_manager

            agent_manager = get_agent_manager()
            if not agent_manager:
                raise MBrainLifecycleError("No agent manager available")

            # Find the agent session
            all_sessions: list[Any] = []
            for project_sessions in agent_manager.sessions.values():
                all_sessions.extend(project_sessions.values())

            agent_session = None
            for session in all_sessions:
                if session.agent_id == agent_id:
                    agent_session = session
                    break

            if (
                not agent_session
                or agent_session.metadata.get("is_mbrain", False) is not True
            ):
                raise MBrainLifecycleError(
                    f"M-Brain session not found for agent {agent_id}"
                )

            # Check if executor is stored in session metadata
            stored_executor = agent_session.metadata.get("mbrain_executor")
            if stored_executor:
                executor_instance = stored_executor
                logger.info(
                    f"Using stored executor from session metadata for agent {agent_id}"
                )
            else:
                # Get the mbrain config
                mbrain_type = agent_session.metadata.get("agent_type")
                mbrain_config = agent_manager.mbrain_registry.get_config(mbrain_type)
                if not mbrain_config:
                    raise MBrainLifecycleError(
                        f"M-Brain config not found for type {mbrain_type}"
                    )

                # Recreate the executor
                from mind_swarm.agent.mbrain import MBrainExecutor
                from mind_swarm.agent.memory.hierarchical_memory import (
                    HierarchicalMemory,
                )

                executor_instance = MBrainExecutor(
                    mbrain_config=mbrain_config,
                    hierarchical_memory=HierarchicalMemory(),
                )

                # Setup the executor
                await executor_instance.setup(
                    subspace_name=context.subspace_name,
                    agent_id=agent_id,
                    agent_email=context.agent_email,
                    agent_config={
                        "model_name": mbrain_config.default_ai_config.get("model"),
                        "context_length": mbrain_config.default_ai_config.get(
                            "context_length", 131072
                        ),
                        "provider": mbrain_config.default_ai_config.get(
                            "provider", "openrouter"
                        ),
                        "temperature": mbrain_config.default_ai_config.get(
                            "temperature", 0.5
                        ),
                        "max_tokens": mbrain_config.default_ai_config.get(
                            "max_tokens", 4096
                        ),
                    },
                )

                logger.info(f"Successfully recreated executor for agent {agent_id}")

        # Wake the agent
        context = await manager.wake_agent(agent_id, executor_instance)

        # Get the executor instance
        executor = context.executor_instance
        if not executor:
            raise MBrainLifecycleError(
                f"No executor available for agent {agent_id} after wake"
            )

        # Execute with optional timeout
        if timeout_seconds:
            result = await asyncio.wait_for(
                executor.process_wake(context.agent_home_path), timeout=timeout_seconds
            )
        else:
            result = await executor.process_wake(context.agent_home_path)

        # Update metrics
        context.last_execution_result = result
        context.metrics.total_executions += 1
        if result.get("success", True):  # Assume success if not specified
            context.metrics.successful_executions += 1
        else:
            context.metrics.failed_executions += 1

        logger.info(f"Successfully executed M-Brain agent {agent_id}")
        return result  # type: ignore[no-any-return]

    except asyncio.TimeoutError:
        logger.warning(
            f"M-Brain agent {agent_id} execution timed out after {timeout_seconds}s"
        )
        raise
    except Exception as e:
        logger.error(f"Failed to wake and execute M-Brain agent {agent_id}: {e}")

        # Update error metrics
        context = manager.get_agent_context(agent_id)
        if context:
            context.last_error = str(e)
            context.metrics.failed_executions += 1

        raise MBrainLifecycleError(f"Failed to execute M-Brain agent: {e}") from e


async def sleep_mbrain_gracefully(
    agent_id: str,
    save_state: bool = True,
    shutdown_timeout: float = 30.0,
) -> bool:
    """Gracefully put an M-Brain agent to sleep with proper cleanup.

    Args:
        agent_id: Agent to put to sleep
        save_state: Whether to save state before sleeping
        shutdown_timeout: Timeout for graceful shutdown

    Returns:
        True if sleep was successful, False otherwise
    """
    try:
        manager = get_lifecycle_manager()
        context = manager.get_agent_context(agent_id)

        if not context:
            logger.warning(f"M-Brain agent {agent_id} not found for sleep")
            return False

        if context.current_state == MBrainLifecycleState.ASLEEP:
            logger.info(f"M-Brain agent {agent_id} is already asleep")
            return True

        # Graceful shutdown with timeout
        try:
            await asyncio.wait_for(
                manager.sleep_agent(agent_id, save_state), timeout=shutdown_timeout
            )
            return True
        except asyncio.TimeoutError:
            logger.warning(f"Sleep timeout for agent {agent_id}, forcing shutdown")

            # Force shutdown without state saving
            await manager.sleep_agent(agent_id, save_state=False)
            return False

    except Exception as e:
        logger.error(f"Failed to put M-Brain agent {agent_id} to sleep: {e}")
        return False


async def pause_mbrain_for_resource_management(
    agent_id: str,
    reason: str = "Resource reallocation",
) -> bool:
    """Pause an M-Brain agent for resource management purposes.

    Args:
        agent_id: Agent to pause
        reason: Reason for pausing

    Returns:
        True if pause was successful, False otherwise
    """
    try:
        manager = get_lifecycle_manager()
        await manager.pause_agent(agent_id, reason)
        return True

    except Exception as e:
        logger.error(f"Failed to pause M-Brain agent {agent_id}: {e}")
        return False


async def resume_mbrain_with_executor(
    agent_id: str,
    executor_instance: MBrainExecutor,
) -> bool:
    """Resume an M-Brain agent with a new executor instance.

    Args:
        agent_id: Agent to resume
        executor_instance: New executor instance to use

    Returns:
        True if resume was successful, False otherwise
    """
    try:
        manager = get_lifecycle_manager()
        await manager.resume_agent(agent_id, executor_instance)
        return True

    except Exception as e:
        logger.error(f"Failed to resume M-Brain agent {agent_id}: {e}")
        return False


def get_mbrain_status(agent_id: str) -> dict[str, Any] | None:
    """Get detailed status information for an M-Brain agent.

    Args:
        agent_id: Agent to get status for

    Returns:
        Status dictionary or None if agent not found
    """
    manager = get_lifecycle_manager()
    context = manager.get_agent_context(agent_id)

    if not context:
        return None

    return {
        "agent_id": context.agent_id,
        "subspace_name": context.subspace_name,
        "current_state": context.current_state.value,
        "previous_state": context.previous_state.value
        if context.previous_state
        else None,
        "priority": context.priority,
        "has_executor": context.executor_instance is not None,
        "last_execution_result": context.last_execution_result,
        "last_error": context.last_error,
        "metrics": context.metrics.to_dict(),
        "resource_requirements": context.resource_requirements,
    }


def list_mbrain_agents_by_state(
    state: MBrainLifecycleState | None = None,
) -> list[dict[str, Any]]:
    """List all M-Brain agents, optionally filtered by state.

    Args:
        state: Optional state to filter by

    Returns:
        List of agent status dictionaries
    """
    manager = get_lifecycle_manager()
    contexts = manager.list_agents(state)

    return [
        {
            "agent_id": ctx.agent_id,
            "subspace_name": ctx.subspace_name,
            "current_state": ctx.current_state.value,
            "priority": ctx.priority,
            "has_executor": ctx.executor_instance is not None,
            "last_execution_time": ctx.metrics.last_wake_at.isoformat()
            if ctx.metrics.last_wake_at
            else None,
        }
        for ctx in contexts
    ]


def get_mbrain_system_summary() -> dict[str, Any]:
    """Get a summary of the entire M-Brain system state.

    Returns:
        System summary dictionary
    """
    manager = get_lifecycle_manager()
    state_summary = manager.get_state_summary()

    # Calculate totals
    total_agents = sum(state_summary.values())
    active_agents = (
        state_summary.get(MBrainLifecycleState.AWAKE, 0)
        + state_summary.get(MBrainLifecycleState.WAKING, 0)
        + state_summary.get(MBrainLifecycleState.RESUMING, 0)
    )
    sleeping_agents = state_summary.get(MBrainLifecycleState.ASLEEP, 0)
    paused_agents = state_summary.get(MBrainLifecycleState.PAUSED, 0)

    return {
        "total_agents": total_agents,
        "active_agents": active_agents,
        "sleeping_agents": sleeping_agents,
        "paused_agents": paused_agents,
        "state_breakdown": {
            state.value: count for state, count in state_summary.items()
        },
        "agents_with_executors": len(
            [ctx for ctx in manager.list_agents() if ctx.executor_instance is not None]
        ),
    }


async def cleanup_destroyed_agents() -> int:
    """Clean up any agents in destroyed state (should already be removed).

    Returns:
        Number of agents cleaned up
    """
    manager = get_lifecycle_manager()
    destroyed_agents = manager.list_agents(MBrainLifecycleState.DESTROYED)

    cleaned_up = 0
    for context in destroyed_agents:
        try:
            # These should already be removed, but double-check
            if context.agent_id in manager._contexts:
                del manager._contexts[context.agent_id]
                cleaned_up += 1
                logger.warning(
                    f"Cleaned up orphaned destroyed agent: {context.agent_id}"
                )
        except Exception as e:
            logger.error(f"Error cleaning up destroyed agent {context.agent_id}: {e}")

    return cleaned_up
