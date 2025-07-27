"""M-Brain Sleep/Wake State Management System.

This module provides comprehensive sleep/wake state management for M-Brain agents,
integrating with the lifecycle system, mailbox notifications, and automatic
idle timeout handling.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Any

from mind_swarm.core.logging import get_logger

from .mbrain_lifecycle import (
    MBrainLifecycleContext,
    MBrainLifecycleState,
    get_lifecycle_manager,
)
from .mbrain_lifecycle_utils import sleep_mbrain_gracefully, wake_and_execute_mbrain

logger = get_logger(__name__)


class MBrainSleepWakeManager:
    """Manages sleep/wake cycles for M-Brain agents."""

    def __init__(
        self,
        idle_timeout_minutes: int = 30,
        cleanup_interval_minutes: int = 5,
        max_concurrent_wakes: int = 10,
    ):
        """Initialize the sleep/wake manager.

        Args:
            idle_timeout_minutes: Minutes of inactivity before auto-sleep
            cleanup_interval_minutes: How often to check for idle agents
            max_concurrent_wakes: Maximum number of concurrent wake operations
        """
        self.idle_timeout = timedelta(minutes=idle_timeout_minutes)
        self.cleanup_interval = timedelta(minutes=cleanup_interval_minutes)
        self.max_concurrent_wakes = max_concurrent_wakes

        # Tracking
        self._active_wakes: set[str] = set()
        self._last_activity: dict[str, datetime] = {}
        self._cleanup_task: asyncio.Task | None = None
        self._running = False

        # Mail integration
        self._mail_wake_handler: Any | None = None

    async def start(self) -> None:
        """Start the sleep/wake management system."""
        if self._running:
            logger.warning("Sleep/wake manager is already running")
            return

        self._running = True

        # Start cleanup task
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())

        logger.info("M-Brain sleep/wake manager started")

    async def stop(self) -> None:
        """Stop the sleep/wake management system."""
        if not self._running:
            return

        self._running = False

        # Cancel cleanup task
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass

        # Wait for any ongoing wake operations
        while self._active_wakes:
            await asyncio.sleep(0.1)

        logger.info("M-Brain sleep/wake manager stopped")

    def set_mail_wake_handler(self, handler: Any) -> None:
        """Set the original mail wake handler for fallback."""
        self._mail_wake_handler = handler

    async def handle_mail_wake(self, email_address: str) -> None:
        """Handle wake request from mailbox system.

        This is the main entry point for mail-triggered wake events.

        Args:
            email_address: Email address of the agent to wake
        """
        try:
            # Skip external user email addresses - these are not agents
            if "@external." in email_address:
                logger.debug(f"Skipping wake for external user email: {email_address}")
                return

            # Parse email to get agent info
            agent_id, subspace_or_project = self._parse_email_address(email_address)
            logger.info(
                f"[WAKE] Parsed email '{email_address}' -> agent_id='{agent_id}', subspace='{subspace_or_project}'"
            )

            # Check if this is an M-Brain agent
            lifecycle_manager = get_lifecycle_manager()

            # DEBUG: Log all known agents
            logger.info(
                f"[WAKE] Known agents in lifecycle manager: {list(lifecycle_manager._contexts.keys())}"
            )

            # Try with FQN first (for newly created agents)
            fqn_agent_id = f"{agent_id}.{subspace_or_project}"
            context = lifecycle_manager.get_agent_context(fqn_agent_id)

            # Fallback to simple agent_id for backwards compatibility
            if not context:
                context = lifecycle_manager.get_agent_context(agent_id)
            logger.info(f"[WAKE] Lifecycle context for '{agent_id}': {context}")
            if context:
                logger.info(
                    f"[WAKE] Context state: {context.current_state.value if context.current_state else 'None'}"
                )
                logger.info(
                    f"[WAKE] Has executor: {context.executor_instance is not None}"
                )

            if not context:
                # Not an M-Brain agent, delegate to original handler
                if self._mail_wake_handler:
                    await self._mail_wake_handler(email_address)
                else:
                    logger.warning(f"No handler for non-M-Brain agent: {email_address}")
                return

            # Handle M-Brain agent wake
            await self._wake_mbrain_agent(context, "mail_received")

        except Exception as e:
            logger.error(f"Failed to handle mail wake for {email_address}: {e}")

            # Fallback to original handler
            if self._mail_wake_handler:
                try:
                    await self._mail_wake_handler(email_address)
                except Exception as fallback_error:
                    logger.error(f"Fallback handler also failed: {fallback_error}")

    async def _wake_mbrain_agent(
        self,
        context: MBrainLifecycleContext,
        reason: str,
        timeout_seconds: float | None = 300.0,
    ) -> bool:
        """Wake an M-Brain agent and execute it with mail context.

        Args:
            context: M-Brain lifecycle context
            reason: Reason for waking the agent
            timeout_seconds: Execution timeout

        Returns:
            True if wake was successful, False otherwise
        """
        agent_id = context.agent_id

        # Check if already waking
        if agent_id in self._active_wakes:
            logger.info(f"M-Brain agent {agent_id} is already waking, skipping")
            return False

        # Check concurrent wake limit
        if len(self._active_wakes) >= self.max_concurrent_wakes:
            logger.warning(f"Too many concurrent wakes, queueing {agent_id}")
            # Could implement a queue here if needed
            return False

        # Check current state
        if context.current_state == MBrainLifecycleState.AWAKE:
            logger.info(f"M-Brain agent {agent_id} is already awake")
            self._update_activity_time(agent_id)
            return True

        if context.current_state not in [
            MBrainLifecycleState.ASLEEP,
            MBrainLifecycleState.CREATED,
        ]:
            logger.warning(
                f"M-Brain agent {agent_id} is in state {context.current_state.value}, cannot wake"
            )
            return False

        # Start wake process
        self._active_wakes.add(agent_id)
        try:
            # Check mail status and add to context
            from mind_swarm.communication.mailbox import get_mailbox

            mailbox = get_mailbox()
            unread_count = mailbox.get_unread_count(context.agent_email)

            # Add mail context to executor if available
            if (
                context.executor_instance
                and hasattr(context.executor_instance, "state")
                and context.executor_instance.state
            ):
                context.executor_instance.state.agent_context["mail_notification"] = {
                    "has_mail": unread_count > 0,
                    "unread_count": unread_count,
                    "wake_reason": reason,
                    "wake_message": "You have mail" if unread_count > 0 else None,
                }

            logger.info(
                f"Waking M-Brain agent {agent_id}: {reason} "
                f"(unread mail: {unread_count})"
            )

            # Wake and execute the agent
            result = await wake_and_execute_mbrain(
                agent_id=agent_id, timeout_seconds=timeout_seconds
            )

            # Update activity time
            self._update_activity_time(agent_id)

            logger.info(
                f"M-Brain agent {agent_id} execution completed: {result.get('task_summary', 'No summary')}"
            )

            # Put agent back to sleep after execution
            await self._auto_sleep_agent(context, "execution_complete")

            return True

        except Exception as e:
            logger.error(f"Failed to wake M-Brain agent {agent_id}: {e}")
            return False
        finally:
            self._active_wakes.discard(agent_id)

    async def _auto_sleep_agent(
        self, context: MBrainLifecycleContext, reason: str
    ) -> bool:
        """Automatically put an agent to sleep ONLY if no unread mail.

        Args:
            context: M-Brain lifecycle context
            reason: Reason for sleeping

        Returns:
            True if sleep was successful, False otherwise
        """
        agent_id = context.agent_id
        agent_email = context.agent_email

        try:
            # Check for unread mail before sleeping
            from mind_swarm.communication.mailbox import get_mailbox

            mailbox = get_mailbox()

            # Check if agent has unread mail
            has_unread = mailbox.has_unread_mail(agent_email)
            unread_count = 0
            if has_unread:
                unread_count = mailbox.get_unread_count(agent_email)
                logger.info(
                    f"M-Brain agent {agent_id} has {unread_count} unread messages, "
                    f"will wake again after sleeping"
                )

            # Reset brain to starting brain before sleeping
            if context.executor_instance and hasattr(
                context.executor_instance, "state"
            ):
                mbrain_state = context.executor_instance.state
                if (
                    hasattr(mbrain_state, "starting_brain")
                    and mbrain_state.starting_brain
                ):
                    # Reset to starting brain for next wake
                    logger.info(
                        f"Resetting {agent_id} from brain '{mbrain_state.current_state.current_brain}' "
                        f"to starting brain '{mbrain_state.starting_brain}'"
                    )
                    mbrain_state.current_state.current_brain = (
                        mbrain_state.starting_brain
                    )
                    if hasattr(context.executor_instance, "current_brain"):
                        context.executor_instance.current_brain = (
                            mbrain_state.starting_brain
                        )

            # Always proceed with sleep
            logger.info(f"Auto-sleeping M-Brain agent {agent_id}: {reason}")

            success = await sleep_mbrain_gracefully(
                agent_id=agent_id, save_state=True, shutdown_timeout=30.0
            )

            if success:
                logger.info(f"M-Brain agent {agent_id} put to sleep successfully")

                # If there was unread mail, schedule a wake after sleep
                if has_unread:
                    logger.info(
                        f"Scheduling wake for {agent_id} due to {unread_count} unread messages"
                    )
                    # Give a small delay to ensure sleep completes
                    await asyncio.sleep(0.5)
                    asyncio.create_task(self.handle_mail_wake(agent_email))
            else:
                logger.warning(f"Failed to gracefully sleep M-Brain agent {agent_id}")

            return success

        except Exception as e:
            logger.error(f"Failed to auto-sleep M-Brain agent {agent_id}: {e}")
            return False

    async def manually_wake_agent(
        self, agent_id: str, timeout_seconds: float | None = 300.0
    ) -> bool:
        """Manually wake an M-Brain agent.

        Args:
            agent_id: Agent to wake
            timeout_seconds: Execution timeout

        Returns:
            True if wake was successful, False otherwise
        """
        lifecycle_manager = get_lifecycle_manager()
        context = lifecycle_manager.get_agent_context(agent_id)

        if not context:
            logger.error(f"M-Brain agent {agent_id} not found")
            return False

        return await self._wake_mbrain_agent(context, "manual_wake", timeout_seconds)

    async def manually_sleep_agent(self, agent_id: str) -> bool:
        """Manually put an M-Brain agent to sleep.

        Args:
            agent_id: Agent to put to sleep

        Returns:
            True if sleep was successful, False otherwise
        """
        lifecycle_manager = get_lifecycle_manager()
        context = lifecycle_manager.get_agent_context(agent_id)

        if not context:
            logger.error(f"M-Brain agent {agent_id} not found")
            return False

        return await self._auto_sleep_agent(context, "manual_sleep")

    def _update_activity_time(self, agent_id: str) -> None:
        """Update the last activity time for an agent."""
        self._last_activity[agent_id] = datetime.utcnow()

    def _get_idle_agents(self) -> list[MBrainLifecycleContext]:
        """Get list of agents that have been idle too long."""
        now = datetime.utcnow()
        idle_agents = []

        lifecycle_manager = get_lifecycle_manager()
        awake_agents = lifecycle_manager.list_agents(MBrainLifecycleState.AWAKE)

        for context in awake_agents:
            agent_id = context.agent_id
            last_activity = self._last_activity.get(agent_id)

            if last_activity is None:
                # No activity recorded, consider idle
                idle_agents.append(context)
            elif now - last_activity > self.idle_timeout:
                # Been idle too long
                idle_agents.append(context)

        return idle_agents

    async def _cleanup_loop(self) -> None:
        """Background loop to clean up idle agents."""
        while self._running:
            try:
                await self._cleanup_idle_agents()
                await asyncio.sleep(self.cleanup_interval.total_seconds())
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in cleanup loop: {e}")
                await asyncio.sleep(60)  # Wait a minute before retrying

    async def _cleanup_idle_agents(self) -> None:
        """Clean up agents that have been idle too long."""
        idle_agents = self._get_idle_agents()

        if not idle_agents:
            return

        logger.info(f"Found {len(idle_agents)} idle M-Brain agents to clean up")

        # Sleep idle agents (limit concurrent operations)
        semaphore = asyncio.Semaphore(5)  # Max 5 concurrent sleeps

        async def sleep_agent(context: MBrainLifecycleContext) -> None:
            async with semaphore:
                await self._auto_sleep_agent(context, "idle_timeout")

        # Create tasks for all idle agents
        tasks = [sleep_agent(context) for context in idle_agents]

        # Wait for all sleep operations to complete
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def _parse_email_address(self, email_address: str) -> tuple[str, str]:
        """Parse email address to get agent_id and subspace/project.

        Args:
            email_address: Email address to parse

        Returns:
            Tuple of (agent_id, subspace_or_project)
        """
        try:
            # Use the existing email parsing from mailbox
            from mind_swarm.communication.mailbox import parse_email_address

            return parse_email_address(email_address)
        except Exception as e:
            logger.error(f"Failed to parse email address {email_address}: {e}")
            raise

    def get_sleep_wake_status(self) -> dict[str, Any]:
        """Get current status of the sleep/wake system.

        Returns:
            Status dictionary with system metrics
        """
        lifecycle_manager = get_lifecycle_manager()

        # Count agents by state
        awake_count = len(lifecycle_manager.list_agents(MBrainLifecycleState.AWAKE))
        asleep_count = len(lifecycle_manager.list_agents(MBrainLifecycleState.ASLEEP))

        # Get idle agent count
        idle_agents = self._get_idle_agents()

        return {
            "running": self._running,
            "awake_agents": awake_count,
            "asleep_agents": asleep_count,
            "idle_agents": len(idle_agents),
            "active_wakes": len(self._active_wakes),
            "idle_timeout_minutes": self.idle_timeout.total_seconds() / 60,
            "cleanup_interval_minutes": self.cleanup_interval.total_seconds() / 60,
            "max_concurrent_wakes": self.max_concurrent_wakes,
        }

    async def force_cleanup_all_idle(self) -> int:
        """Force cleanup of all currently idle agents.

        Returns:
            Number of agents that were put to sleep
        """
        idle_agents = self._get_idle_agents()

        if not idle_agents:
            logger.info("No idle M-Brain agents to clean up")
            return 0

        logger.info(f"Force cleaning up {len(idle_agents)} idle M-Brain agents")

        # Sleep all idle agents
        sleep_count = 0
        for context in idle_agents:
            try:
                success = await self._auto_sleep_agent(context, "force_cleanup")
                if success:
                    sleep_count += 1
            except Exception as e:
                logger.error(f"Failed to force sleep agent {context.agent_id}: {e}")

        logger.info(
            f"Force cleanup completed: {sleep_count}/{len(idle_agents)} agents put to sleep"
        )
        return sleep_count


# Global instance
_sleep_wake_manager: MBrainSleepWakeManager | None = None


def get_sleep_wake_manager() -> MBrainSleepWakeManager:
    """Get the global M-Brain sleep/wake manager instance."""
    global _sleep_wake_manager
    if _sleep_wake_manager is None:
        _sleep_wake_manager = MBrainSleepWakeManager()
    return _sleep_wake_manager


async def start_sleep_wake_system(
    idle_timeout_minutes: int = 30,
    cleanup_interval_minutes: int = 5,
    max_concurrent_wakes: int = 10,
) -> MBrainSleepWakeManager:
    """Start the M-Brain sleep/wake management system.

    Args:
        idle_timeout_minutes: Minutes of inactivity before auto-sleep
        cleanup_interval_minutes: How often to check for idle agents
        max_concurrent_wakes: Maximum number of concurrent wake operations

    Returns:
        The sleep/wake manager instance
    """
    global _sleep_wake_manager
    _sleep_wake_manager = MBrainSleepWakeManager(
        idle_timeout_minutes=idle_timeout_minutes,
        cleanup_interval_minutes=cleanup_interval_minutes,
        max_concurrent_wakes=max_concurrent_wakes,
    )

    await _sleep_wake_manager.start()
    return _sleep_wake_manager


async def stop_sleep_wake_system() -> None:
    """Stop the M-Brain sleep/wake management system."""
    if _sleep_wake_manager:
        await _sleep_wake_manager.stop()


async def wake_mbrain_by_email(email_address: str) -> bool:
    """Wake an M-Brain agent by email address (for mailbox integration).

    Args:
        email_address: Email address of the agent to wake

    Returns:
        True if wake was successful, False otherwise
    """
    manager = get_sleep_wake_manager()
    try:
        await manager.handle_mail_wake(email_address)
        return True
    except Exception as e:
        logger.error(f"Failed to wake M-Brain agent by email {email_address}: {e}")
        return False


async def manually_wake_mbrain(
    agent_id: str, timeout_seconds: float | None = 300.0
) -> bool:
    """Manually wake an M-Brain agent.

    Args:
        agent_id: Agent to wake
        timeout_seconds: Execution timeout

    Returns:
        True if wake was successful, False otherwise
    """
    manager = get_sleep_wake_manager()
    return await manager.manually_wake_agent(agent_id, timeout_seconds)


async def manually_sleep_mbrain(agent_id: str) -> bool:
    """Manually put an M-Brain agent to sleep.

    Args:
        agent_id: Agent to put to sleep

    Returns:
        True if sleep was successful, False otherwise
    """
    manager = get_sleep_wake_manager()
    return await manager.manually_sleep_agent(agent_id)


def get_sleep_wake_status() -> dict[str, Any]:
    """Get current status of the sleep/wake system."""
    manager = get_sleep_wake_manager()
    return manager.get_sleep_wake_status()


async def cleanup_all_idle_agents() -> int:
    """Force cleanup of all currently idle agents.

    Returns:
        Number of agents that were put to sleep
    """
    manager = get_sleep_wake_manager()
    return await manager.force_cleanup_all_idle()
