"""M-Brain lifecycle management system.

This module handles the complete lifecycle of M-Brain agents including:
- CREATE: Initial agent creation and setup
- WAKE: Resume from sleep or start fresh execution
- SLEEP: Save state and suspend execution
- PAUSE: Temporary suspension for resource management
- RESUME: Continue from pause
- DESTROY: Complete cleanup and termination

The lifecycle system supports resource-limited executor pools and persistent state management.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Optional

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class MBrainLifecycleState(Enum):
    """M-Brain lifecycle states."""

    # Creation and initialization
    CREATING = "creating"  # Agent is being created
    CREATED = "created"  # Agent created but not active

    # Active execution states
    WAKING = "waking"  # Agent is waking up
    AWAKE = "awake"  # Agent is active and processing

    # Suspension states
    SLEEPING = "sleeping"  # Agent is going to sleep
    ASLEEP = "asleep"  # Agent is in persistent sleep
    PAUSING = "pausing"  # Agent is being paused
    PAUSED = "paused"  # Agent is temporarily paused
    RESUMING = "resuming"  # Agent is resuming from pause

    # Termination states
    DESTROYING = "destroying"  # Agent is being destroyed
    DESTROYED = "destroyed"  # Agent has been destroyed


class MBrainLifecycleEvent(Enum):
    """M-Brain lifecycle events that trigger state transitions."""

    CREATE = "create"  # Create new agent
    WAKE = "wake"  # Wake from sleep or start fresh
    SLEEP = "sleep"  # Put to sleep with state persistence
    PAUSE = "pause"  # Temporarily pause for resource management
    RESUME = "resume"  # Resume from pause
    DESTROY = "destroy"  # Completely destroy agent


@dataclass
class MBrainLifecycleMetrics:
    """Metrics for M-Brain lifecycle tracking."""

    created_at: datetime = field(default_factory=datetime.utcnow)
    last_wake_at: Optional[datetime] = None
    last_sleep_at: Optional[datetime] = None
    last_pause_at: Optional[datetime] = None
    last_resume_at: Optional[datetime] = None

    total_wake_count: int = 0
    total_sleep_count: int = 0
    total_pause_count: int = 0
    total_resume_count: int = 0

    total_active_time: timedelta = field(default_factory=lambda: timedelta())
    total_sleep_time: timedelta = field(default_factory=lambda: timedelta())
    total_pause_time: timedelta = field(default_factory=lambda: timedelta())

    # Execution metrics
    total_executions: int = 0
    successful_executions: int = 0
    failed_executions: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Convert metrics to dictionary for persistence."""
        return {
            "created_at": self.created_at.isoformat(),
            "last_wake_at": self.last_wake_at.isoformat()
            if self.last_wake_at
            else None,
            "last_sleep_at": self.last_sleep_at.isoformat()
            if self.last_sleep_at
            else None,
            "last_pause_at": self.last_pause_at.isoformat()
            if self.last_pause_at
            else None,
            "last_resume_at": self.last_resume_at.isoformat()
            if self.last_resume_at
            else None,
            "total_wake_count": self.total_wake_count,
            "total_sleep_count": self.total_sleep_count,
            "total_pause_count": self.total_pause_count,
            "total_resume_count": self.total_resume_count,
            "total_active_time": self.total_active_time.total_seconds(),
            "total_sleep_time": self.total_sleep_time.total_seconds(),
            "total_pause_time": self.total_pause_time.total_seconds(),
            "total_executions": self.total_executions,
            "successful_executions": self.successful_executions,
            "failed_executions": self.failed_executions,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MBrainLifecycleMetrics":
        """Create metrics from dictionary data."""
        metrics = cls()
        metrics.created_at = datetime.fromisoformat(data["created_at"])
        metrics.last_wake_at = (
            datetime.fromisoformat(data["last_wake_at"])
            if data.get("last_wake_at")
            else None
        )
        metrics.last_sleep_at = (
            datetime.fromisoformat(data["last_sleep_at"])
            if data.get("last_sleep_at")
            else None
        )
        metrics.last_pause_at = (
            datetime.fromisoformat(data["last_pause_at"])
            if data.get("last_pause_at")
            else None
        )
        metrics.last_resume_at = (
            datetime.fromisoformat(data["last_resume_at"])
            if data.get("last_resume_at")
            else None
        )
        metrics.total_wake_count = data.get("total_wake_count", 0)
        metrics.total_sleep_count = data.get("total_sleep_count", 0)
        metrics.total_pause_count = data.get("total_pause_count", 0)
        metrics.total_resume_count = data.get("total_resume_count", 0)
        metrics.total_active_time = timedelta(seconds=data.get("total_active_time", 0))
        metrics.total_sleep_time = timedelta(seconds=data.get("total_sleep_time", 0))
        metrics.total_pause_time = timedelta(seconds=data.get("total_pause_time", 0))
        metrics.total_executions = data.get("total_executions", 0)
        metrics.successful_executions = data.get("successful_executions", 0)
        metrics.failed_executions = data.get("failed_executions", 0)
        return metrics


@dataclass
class MBrainLifecycleContext:
    """Context information for M-Brain lifecycle operations."""

    agent_id: str
    subspace_name: str
    agent_email: str
    agent_home_path: str

    # Current state
    current_state: MBrainLifecycleState = MBrainLifecycleState.CREATED
    previous_state: Optional[MBrainLifecycleState] = None

    # Metrics and tracking
    metrics: MBrainLifecycleMetrics = field(default_factory=MBrainLifecycleMetrics)

    # Runtime information
    executor_instance: Any = None  # MBrainExecutor instance when active
    last_execution_result: Optional[dict[str, Any]] = None
    last_error: Optional[str] = None

    # Resource management
    priority: int = 1  # Higher numbers = higher priority for executor allocation
    resource_requirements: dict[str, Any] = field(default_factory=dict)

    def update_state(
        self,
        new_state: MBrainLifecycleState,
        event: Optional[MBrainLifecycleEvent] = None,
    ) -> None:
        """Update the lifecycle state and track the transition."""
        self.previous_state = self.current_state
        self.current_state = new_state

        # Update metrics based on the event
        now = datetime.utcnow()
        if event == MBrainLifecycleEvent.WAKE:
            self.metrics.last_wake_at = now
            self.metrics.total_wake_count += 1
        elif event == MBrainLifecycleEvent.SLEEP:
            self.metrics.last_sleep_at = now
            self.metrics.total_sleep_count += 1
        elif event == MBrainLifecycleEvent.PAUSE:
            self.metrics.last_pause_at = now
            self.metrics.total_pause_count += 1
        elif event == MBrainLifecycleEvent.RESUME:
            self.metrics.last_resume_at = now
            self.metrics.total_resume_count += 1

        logger.info(
            f"M-Brain {self.agent_id} state transition: {self.previous_state.value if self.previous_state else 'None'} -> {new_state.value}"
        )


class MBrainLifecycleManager:
    """Manages M-Brain lifecycle events and state transitions."""

    def __init__(self) -> None:
        """Initialize the lifecycle manager."""
        self._contexts: dict[str, MBrainLifecycleContext] = {}
        self._state_transitions: dict[
            MBrainLifecycleState, dict[MBrainLifecycleEvent, MBrainLifecycleState]
        ] = {
            # From CREATED state
            MBrainLifecycleState.CREATED: {
                MBrainLifecycleEvent.WAKE: MBrainLifecycleState.WAKING,
                MBrainLifecycleEvent.SLEEP: MBrainLifecycleState.SLEEPING,  # Allow direct sleep from created
                MBrainLifecycleEvent.DESTROY: MBrainLifecycleState.DESTROYING,
            },
            # From WAKING state
            MBrainLifecycleState.WAKING: {
                MBrainLifecycleEvent.SLEEP: MBrainLifecycleState.SLEEPING,
                MBrainLifecycleEvent.PAUSE: MBrainLifecycleState.PAUSING,
                MBrainLifecycleEvent.DESTROY: MBrainLifecycleState.DESTROYING,
            },
            # From AWAKE state
            MBrainLifecycleState.AWAKE: {
                MBrainLifecycleEvent.SLEEP: MBrainLifecycleState.SLEEPING,
                MBrainLifecycleEvent.PAUSE: MBrainLifecycleState.PAUSING,
                MBrainLifecycleEvent.DESTROY: MBrainLifecycleState.DESTROYING,
            },
            # From ASLEEP state
            MBrainLifecycleState.ASLEEP: {
                MBrainLifecycleEvent.WAKE: MBrainLifecycleState.WAKING,
                MBrainLifecycleEvent.DESTROY: MBrainLifecycleState.DESTROYING,
            },
            # From PAUSED state
            MBrainLifecycleState.PAUSED: {
                MBrainLifecycleEvent.RESUME: MBrainLifecycleState.RESUMING,
                MBrainLifecycleEvent.SLEEP: MBrainLifecycleState.SLEEPING,
                MBrainLifecycleEvent.DESTROY: MBrainLifecycleState.DESTROYING,
            },
            # From RESUMING state
            MBrainLifecycleState.RESUMING: {
                MBrainLifecycleEvent.SLEEP: MBrainLifecycleState.SLEEPING,
                MBrainLifecycleEvent.PAUSE: MBrainLifecycleState.PAUSING,
                MBrainLifecycleEvent.DESTROY: MBrainLifecycleState.DESTROYING,
            },
        }

    async def create_agent(
        self,
        agent_id: str,
        subspace_name: str,
        agent_email: str,
        agent_home_path: str,
        priority: int = 1,
        resource_requirements: Optional[dict[str, Any]] = None,
    ) -> MBrainLifecycleContext:
        """Create a new M-Brain agent lifecycle context.

        Args:
            agent_id: Unique identifier for the agent
            subspace_name: Subspace the agent belongs to
            agent_email: Agent's email address
            agent_home_path: Path to agent's home directory
            priority: Priority level for executor allocation (higher = more priority)
            resource_requirements: Resource requirements for the agent

        Returns:
            MBrainLifecycleContext for the created agent
        """
        if agent_id in self._contexts:
            raise ValueError(f"M-Brain agent {agent_id} already exists")

        context = MBrainLifecycleContext(
            agent_id=agent_id,
            subspace_name=subspace_name,
            agent_email=agent_email,
            agent_home_path=agent_home_path,
            current_state=MBrainLifecycleState.CREATING,
            priority=priority,
            resource_requirements=resource_requirements or {},
        )

        self._contexts[agent_id] = context

        # Complete creation
        context.update_state(MBrainLifecycleState.CREATED, MBrainLifecycleEvent.CREATE)

        logger.info(f"Created M-Brain agent lifecycle context: {agent_id}")
        return context

    async def wake_agent(
        self, agent_id: str, executor_instance: Any = None
    ) -> MBrainLifecycleContext:
        """Wake an M-Brain agent from sleep or start fresh execution.

        Args:
            agent_id: Agent to wake
            executor_instance: Optional MBrainExecutor instance to associate

        Returns:
            Updated lifecycle context

        Raises:
            ValueError: If agent doesn't exist or transition is invalid
        """
        context = self._get_context(agent_id)
        self._validate_transition(context, MBrainLifecycleEvent.WAKE)

        # Update state to waking
        context.update_state(MBrainLifecycleState.WAKING, MBrainLifecycleEvent.WAKE)

        # Associate executor if provided
        if executor_instance:
            context.executor_instance = executor_instance

        # Transition to awake state
        context.update_state(MBrainLifecycleState.AWAKE)

        logger.info(f"M-Brain agent {agent_id} is now awake and ready for execution")
        return context

    async def sleep_agent(
        self, agent_id: str, save_state: bool = True
    ) -> MBrainLifecycleContext:
        """Put an M-Brain agent to sleep with optional state persistence.

        Args:
            agent_id: Agent to put to sleep
            save_state: Whether to save agent state before sleeping

        Returns:
            Updated lifecycle context

        Raises:
            ValueError: If agent doesn't exist or transition is invalid
        """
        context = self._get_context(agent_id)
        self._validate_transition(context, MBrainLifecycleEvent.SLEEP)

        # Update state to sleeping
        context.update_state(MBrainLifecycleState.SLEEPING, MBrainLifecycleEvent.SLEEP)

        # Save state if requested and executor is available
        if save_state and context.executor_instance:
            try:
                success = await context.executor_instance.save_state(
                    context.agent_home_path
                )
                if not success:
                    logger.warning(f"Failed to save state for M-Brain agent {agent_id}")
            except Exception as e:
                logger.error(f"Error saving state for M-Brain agent {agent_id}: {e}")

        # Clean up executor reference
        if context.executor_instance:
            try:
                await context.executor_instance.shutdown(
                    context.agent_home_path, save_state=False
                )  # Already saved above
            except Exception as e:
                logger.warning(f"Error shutting down executor for {agent_id}: {e}")
            finally:
                context.executor_instance = None

        # Transition to asleep state
        context.update_state(MBrainLifecycleState.ASLEEP)

        logger.info(f"M-Brain agent {agent_id} is now asleep")
        return context

    async def pause_agent(
        self, agent_id: str, reason: str = "Resource management"
    ) -> MBrainLifecycleContext:
        """Temporarily pause an M-Brain agent for resource management.

        Args:
            agent_id: Agent to pause
            reason: Reason for pausing

        Returns:
            Updated lifecycle context

        Raises:
            ValueError: If agent doesn't exist or transition is invalid
        """
        context = self._get_context(agent_id)
        self._validate_transition(context, MBrainLifecycleEvent.PAUSE)

        # Update state to pausing
        context.update_state(MBrainLifecycleState.PAUSING, MBrainLifecycleEvent.PAUSE)

        # Note: Unlike sleep, we don't save state or shutdown executor
        # This is a temporary pause for resource reallocation

        # Transition to paused state
        context.update_state(MBrainLifecycleState.PAUSED)

        logger.info(f"M-Brain agent {agent_id} is now paused: {reason}")
        return context

    async def resume_agent(
        self, agent_id: str, executor_instance: Any = None
    ) -> MBrainLifecycleContext:
        """Resume an M-Brain agent from pause.

        Args:
            agent_id: Agent to resume
            executor_instance: Optional new MBrainExecutor instance

        Returns:
            Updated lifecycle context

        Raises:
            ValueError: If agent doesn't exist or transition is invalid
        """
        context = self._get_context(agent_id)
        self._validate_transition(context, MBrainLifecycleEvent.RESUME)

        # Update state to resuming
        context.update_state(MBrainLifecycleState.RESUMING, MBrainLifecycleEvent.RESUME)

        # Associate new executor if provided
        if executor_instance:
            context.executor_instance = executor_instance

        # Transition to awake state
        context.update_state(MBrainLifecycleState.AWAKE)

        logger.info(f"M-Brain agent {agent_id} has resumed from pause")
        return context

    async def destroy_agent(self, agent_id: str, save_state: bool = False) -> None:
        """Completely destroy an M-Brain agent and clean up resources.

        Args:
            agent_id: Agent to destroy
            save_state: Whether to save final state before destruction
        """
        context = self._get_context(agent_id)
        self._validate_transition(context, MBrainLifecycleEvent.DESTROY)

        # Update state to destroying
        context.update_state(
            MBrainLifecycleState.DESTROYING, MBrainLifecycleEvent.DESTROY
        )

        # Save final state if requested and executor is available
        if save_state and context.executor_instance:
            try:
                await context.executor_instance.save_state(context.agent_home_path)
                logger.info(f"Saved final state for M-Brain agent {agent_id}")
            except Exception as e:
                logger.error(f"Error saving final state for {agent_id}: {e}")

        # Shutdown executor if present
        if context.executor_instance:
            try:
                await context.executor_instance.shutdown(
                    context.agent_home_path, save_state=False
                )
            except Exception as e:
                logger.warning(f"Error shutting down executor for {agent_id}: {e}")

        # Update state to destroyed
        context.update_state(MBrainLifecycleState.DESTROYED)

        # Remove from active contexts
        del self._contexts[agent_id]

        logger.info(f"M-Brain agent {agent_id} has been destroyed")

    def get_agent_context(self, agent_id: str) -> Optional[MBrainLifecycleContext]:
        """Get the lifecycle context for an agent.

        Args:
            agent_id: Agent ID to get context for

        Returns:
            MBrainLifecycleContext if found, None otherwise
        """
        return self._contexts.get(agent_id)

    def list_agents(
        self, state_filter: Optional[MBrainLifecycleState] = None
    ) -> list[MBrainLifecycleContext]:
        """List all agents, optionally filtered by state.

        Args:
            state_filter: Optional state to filter by

        Returns:
            List of matching lifecycle contexts
        """
        if state_filter:
            return [
                ctx
                for ctx in self._contexts.values()
                if ctx.current_state == state_filter
            ]
        return list(self._contexts.values())

    def get_state_summary(self) -> dict[MBrainLifecycleState, int]:
        """Get a summary of agent counts by state.

        Returns:
            Dictionary mapping states to agent counts
        """
        summary = {}
        for state in MBrainLifecycleState:
            summary[state] = len(
                [ctx for ctx in self._contexts.values() if ctx.current_state == state]
            )
        return summary

    def _get_context(self, agent_id: str) -> MBrainLifecycleContext:
        """Get context for an agent, raising error if not found."""
        if agent_id not in self._contexts:
            raise ValueError(f"M-Brain agent {agent_id} not found")
        return self._contexts[agent_id]

    def _validate_transition(
        self, context: MBrainLifecycleContext, event: MBrainLifecycleEvent
    ) -> None:
        """Validate that a lifecycle transition is allowed."""
        current_state = context.current_state

        if current_state not in self._state_transitions:
            raise ValueError(f"No transitions defined for state {current_state.value}")

        if event not in self._state_transitions[current_state]:
            raise ValueError(
                f"Invalid transition: cannot {event.value} from state {current_state.value}"
            )


# Global lifecycle manager instance
_lifecycle_manager: Optional[MBrainLifecycleManager] = None


def get_lifecycle_manager() -> MBrainLifecycleManager:
    """Get the global M-Brain lifecycle manager instance."""
    global _lifecycle_manager
    if _lifecycle_manager is None:
        _lifecycle_manager = MBrainLifecycleManager()
    return _lifecycle_manager


async def create_mbrain_agent(
    agent_id: str,
    subspace_name: str,
    agent_email: str,
    agent_home_path: str,
    priority: int = 1,
    resource_requirements: Optional[dict[str, Any]] = None,
) -> MBrainLifecycleContext:
    """Convenience function to create an M-Brain agent."""
    manager = get_lifecycle_manager()
    return await manager.create_agent(
        agent_id=agent_id,
        subspace_name=subspace_name,
        agent_email=agent_email,
        agent_home_path=agent_home_path,
        priority=priority,
        resource_requirements=resource_requirements,
    )


async def wake_mbrain_agent(
    agent_id: str, executor_instance: Any = None
) -> MBrainLifecycleContext:
    """Convenience function to wake an M-Brain agent."""
    manager = get_lifecycle_manager()
    return await manager.wake_agent(agent_id, executor_instance)


async def sleep_mbrain_agent(
    agent_id: str, save_state: bool = True
) -> MBrainLifecycleContext:
    """Convenience function to put an M-Brain agent to sleep."""
    manager = get_lifecycle_manager()
    return await manager.sleep_agent(agent_id, save_state)


async def pause_mbrain_agent(
    agent_id: str, reason: str = "Resource management"
) -> MBrainLifecycleContext:
    """Convenience function to pause an M-Brain agent."""
    manager = get_lifecycle_manager()
    return await manager.pause_agent(agent_id, reason)


async def resume_mbrain_agent(
    agent_id: str, executor_instance: Any = None
) -> MBrainLifecycleContext:
    """Convenience function to resume an M-Brain agent."""
    manager = get_lifecycle_manager()
    return await manager.resume_agent(agent_id, executor_instance)


async def destroy_mbrain_agent(agent_id: str, save_state: bool = False) -> None:
    """Convenience function to destroy an M-Brain agent."""
    manager = get_lifecycle_manager()
    await manager.destroy_agent(agent_id, save_state)
