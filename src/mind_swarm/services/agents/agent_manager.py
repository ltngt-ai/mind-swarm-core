"""
Agent Manager for managing agent lifecycle.

This module manages agent creation, destruction, and mail-based activation.
Agents have two states: ACTIVE (processing) and IDLE (waiting for mail).
"""

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mind_swarm.agent import AgentSession, AgentState

# Legacy agent imports removed - using M-brain only architecture
from mind_swarm.agent.tools_loader import load_runtime_tools
from mind_swarm.communication.mailbox import (
    get_mailbox,
    make_email_address,
    parse_email_address,
)
from mind_swarm.core.logging import get_logger
from mind_swarm.tools.tool_registry import get_tool_registry

logger = get_logger(__name__)

# Maximum number of wake iterations to prevent infinite loops
# This should match or exceed MAX_CONTINUATIONS in ai_loop.py
MAX_WAKE_ITERATIONS = 100


class AgentManager:
    """Manages agent sessions following agent-first principles."""

    def __init__(
        self,
        config: dict[str, Any],
        notification_callback: Any = None,
        project_manager: Any = None,
    ) -> None:
        self.config = config
        # Project-scoped agents: {project_id: {agent_id: session}}
        self.sessions: dict[str, dict[str, AgentSession]] = {}
        self._background_tasks: set[asyncio.Task] = set()
        self._running = False

        # Notification callback for WebSocket events
        self._notification_callback = notification_callback

        # Project manager reference
        self.project_manager = project_manager

        # Initialize core components
        self._init_core_components()

    def _init_core_components(self) -> None:
        """Initialize components following current architecture."""
        # Path manager - will be set per project when agents are created
        self.path_manager = None

        # Legacy agent registry removed - using M-brain only
        runtime_paths = self.config.get("runtime_paths", [])
        if not runtime_paths:
            logger.warning(
                "No runtime paths configured, M-brain types won't be available"
            )
            runtime_paths = []

        # Initialize M-brain registry
        from mind_swarm.agent.mbrain import get_mbrain_registry

        self.mbrain_registry = get_mbrain_registry()
        if runtime_paths:
            self.mbrain_registry.set_runtime_path(Path(runtime_paths[0]))
            self.mbrain_registry.load_from_runtime()
            logger.info(
                f"Loaded {len(self.mbrain_registry.list_configs())} M-brain types from runtime"
            )

            # No ID conflicts to check - M-brain only

        self.tool_registry = get_tool_registry()

        # Runtime loader for hot reload support
        self.runtime_loader: Any | None = None

        # Load tools from runtime system
        self.runtime_loader = load_runtime_tools(self.config, self.tool_registry)

        logger.info(
            f"Tool registry initialized with {self.tool_registry.get_available_tool_count()} available tools"
        )

        # AI Loop Manager removed - M-brain only architecture

        # Mailbox
        self.mailbox = get_mailbox()

        # Enable hot reload for runtime components
        if self.runtime_loader and runtime_paths:
            # Create hot reloader for agents to register with
            from mind_swarm.runtime.hot_reload import create_hot_reload_system

            self.hot_reloader = create_hot_reload_system(self.runtime_loader)
            self.hot_reloader.start_watching()
            logger.info("Hot reload system initialized and watching for changes")

        # AGENT PATTERN: Register ourselves as the wake handler
        # ONLY the mailbox can wake agents, and it calls us to do it

        # Initialize M-Brain sleep/wake system
        self._mbrain_sleep_wake_manager: Any = None
        self._initialize_mbrain_sleep_wake_system()

        # MLflow will be initialized separately for M-Brain agents

    def _initialize_mbrain_sleep_wake_system(self) -> None:
        """Initialize the M-Brain sleep/wake management system."""
        from mind_swarm.agent.mbrain.mbrain_sleep_wake_manager import (
            get_sleep_wake_manager,
        )

        # Get configuration for sleep/wake system
        # These will be used when implementing full resource management (GitHub issue #83)
        # idle_timeout = self.config.get("mbrain_idle_timeout_minutes", 30)
        # cleanup_interval = self.config.get("mbrain_cleanup_interval_minutes", 5)
        # max_concurrent_wakes = self.config.get("mbrain_max_concurrent_wakes", 10)
        # Initialize the manager
        self._mbrain_sleep_wake_manager = get_sleep_wake_manager()

        # M-brain agents use their own wake handling - no legacy wake handler needed
        # The M-brain sleep/wake manager handles mail-based wake events directly

        logger.info("M-Brain sleep/wake system initialized")

    # _validate_no_id_conflicts method removed - M-brain only architecture

    def _resolve_agent_session(self, email_address: str) -> AgentSession | None:
        """Resolve an email address to its session.

        Args:
            email_address: Email like 'agent-51@project.server.mind-swarm.ai'

        Returns:
            AgentSession if found, None otherwise
        """
        try:
            agent_id, project_id = parse_email_address(email_address)
            if project_id in self.sessions and agent_id in self.sessions[project_id]:
                return self.sessions[project_id][agent_id]
        except ValueError:
            logger.warning(f"Invalid email address: {email_address}")

        return None

    async def start(self) -> None:
        """Start the agent manager."""
        self._running = True

        # Start the M-Brain sleep/wake system
        if self._mbrain_sleep_wake_manager:
            await self._mbrain_sleep_wake_manager.start()

            # Register with mailbox as the agent wake handler
            self.mailbox.set_agent_wake_handler(
                self._mbrain_sleep_wake_manager.handle_mail_wake
            )
            logger.info("M-Brain sleep/wake system started and registered with mailbox")

        logger.info("Agent manager started")

    async def stop(self) -> None:
        """Stop all agents and cleanup."""
        self._running = False

        # Stop the M-Brain sleep/wake system
        if self._mbrain_sleep_wake_manager:
            await self._mbrain_sleep_wake_manager.stop()
            logger.info("M-Brain sleep/wake system stopped")

        # Stop all agent sessions
        all_sessions: list[AgentSession] = []
        for project_agents in self.sessions.values():
            all_sessions.extend(project_agents.values())

        for session in all_sessions:
            if session.background_task:
                session.background_task.cancel()

        # Wait for all tasks to complete
        await asyncio.gather(*self._background_tasks, return_exceptions=True)

        logger.info("Agent manager stopped")

    # Legacy create_agent method removed - use create_mbrain_in_subspace instead

    async def _create_mbrain_agent(
        self,
        subspace_name: str,
        agent_id: str,
        mbrain_config: Any,  # MBrainConfig
        template_vars: dict[str, Any] | None = None,
        instance_id: str | None = None,
    ) -> AgentSession:
        """Create a new M-brain agent."""
        from mind_swarm.agent.mbrain import MBrainExecutor

        # Create M-brain executor
        from mind_swarm.agent.memory.hierarchical_memory import HierarchicalMemory
        from mind_swarm.communication.mailbox import make_email_address

        executor = MBrainExecutor(
            mbrain_config=mbrain_config,
            hierarchical_memory=HierarchicalMemory(),
        )

        # Setup the executor (initializes state, journal, channel, brains)
        await executor.setup(
            subspace_name=subspace_name,
            agent_id=agent_id,
            agent_email=make_email_address(agent_id, subspace_name),
            agent_config={
                "model_name": mbrain_config.default_ai_config.get("model"),
                "context_length": mbrain_config.default_ai_config.get(
                    "context_length", 131072
                ),
                "provider": mbrain_config.default_ai_config.get(
                    "provider", "openrouter"
                ),
                "temperature": mbrain_config.default_ai_config.get("temperature", 0.5),
                "max_tokens": mbrain_config.default_ai_config.get("max_tokens", 4096),
            },
        )

        # Create a minimal session for registry tracking
        # M-brain agents don't use traditional Agent class
        metadata = {
            "email": make_email_address(agent_id, subspace_name),
            "agent_type": mbrain_config.id,
            "is_mbrain": True,
            "instance_id": instance_id or agent_id,
            "mbrain_executor": executor,  # Store executor reference
        }

        # Create session with placeholder objects for M-brain compatibility
        # TODO: Refactor AgentSession to support M-brain agents properly
        from mind_swarm.agent.ai_execution.ai_loop import AILoop
        from mind_swarm.agent.memory.agent_context import AgentContext

        # Create minimal placeholder objects
        placeholder_context = AgentContext(agent_id=agent_id, project_id=subspace_name)
        placeholder_ai_loop = AILoop(
            config={},
            ai_service=None,  # M-brain doesn't use traditional AI service
            agent_context={"agent_id": agent_id, "project_id": subspace_name},
        )

        session = AgentSession(
            agent_id=agent_id,
            agent_type=mbrain_config.id,
            project_id=subspace_name,
            agent=executor,  # type: ignore # TODO: Refactor AgentSession to support M-brain agents
            ai_loop=placeholder_ai_loop,
            context=placeholder_context,
            state=AgentState.IDLE,
            metadata=metadata,
            enhancement=None,
        )

        # Register in subspace sessions (using subspace_name as key)
        if subspace_name not in self.sessions:
            self.sessions[subspace_name] = {}
        self.sessions[subspace_name][agent_id] = session

        # Register mailbox
        mailbox = get_mailbox()
        mailbox.register_mailbox(
            email_address=metadata["email"],
            agent_id=agent_id,
            project_id=subspace_name,  # Using subspace_name as project_id for now
            metadata={
                "agent_type": mbrain_config.id,
                "is_mbrain": True,
                "created_at": datetime.now(timezone.utc),
            },
        )

        # Register with M-Brain lifecycle system
        try:
            from pathlib import Path

            from mind_swarm.agent.mbrain.mbrain_lifecycle import get_lifecycle_manager
            from mind_swarm.core.settings import get_settings

            # Get agent home directory
            settings = get_settings()
            subspaces_dir = Path(settings.subspaces_dir).expanduser()
            agent_home_path = str(subspaces_dir / subspace_name / "home" / agent_id)

            # Create lifecycle context
            lifecycle_manager = get_lifecycle_manager()
            await lifecycle_manager.create_agent(
                agent_id=agent_id,
                subspace_name=subspace_name,
                agent_email=metadata["email"],
                agent_home_path=agent_home_path,
                priority=1,
            )

            # Associate executor with lifecycle context
            context = lifecycle_manager.get_agent_context(agent_id)
            if context:
                context.executor_instance = executor
                logger.info(
                    f"Registered M-brain agent {agent_id} with lifecycle system"
                )
            else:
                logger.warning(f"Failed to get lifecycle context for agent {agent_id}")

        except Exception as e:
            logger.error(
                f"Failed to register M-brain agent {agent_id} with lifecycle system: {e}"
            )

        logger.info(
            f"Created M-brain agent {agent_id} of type {mbrain_config.id} in subspace {subspace_name}"
        )

        return session

    async def create_mbrain_in_subspace(
        self,
        subspace_name: str,
        agent_id: str,
        mbrain_type: str,
        template_vars: dict[str, Any] | None = None,
        instance_id: str | None = None,
    ) -> AgentSession:
        """Create a new M-brain agent in a subspace.

        This is the new preferred method for creating agents.

        Args:
            subspace_name: Name of the subspace
            agent_id: Unique agent identifier
            mbrain_type: Type of M-brain agent to create
            template_vars: Optional template variables
            instance_id: Optional instance identifier

        Returns:
            AgentSession for the created agent
        """
        # Check if agent already exists in subspace
        email = make_email_address(agent_id, subspace_name)
        if self._resolve_agent_session(email):
            raise ValueError(
                f"Agent {agent_id} already exists in subspace {subspace_name}"
            )

        # Get M-brain config
        mbrain_config = self.mbrain_registry.get_config(mbrain_type)
        if not mbrain_config:
            raise ValueError(f"Unknown M-brain type: {mbrain_type}")

        # Create the M-brain agent
        return await self._create_mbrain_agent(
            subspace_name=subspace_name,
            agent_id=agent_id,
            mbrain_config=mbrain_config,
            template_vars=template_vars,
            instance_id=instance_id,
        )

    # Legacy agent lifecycle methods removed - M-brain agents use different management

    # Legacy agent completion and context policy methods removed - M-brain handles differently

    # Legacy wake method removed - M-brain agents use different wake mechanism via sleep/wake manager

    def get_agent_states(self) -> dict[str, dict[str, Any]]:
        """Get the current state of all agents."""
        result = {}
        for project_id, project_sessions in self.sessions.items():
            for agent_id, session in project_sessions.items():
                email = make_email_address(agent_id, project_id)
                result[email] = {
                    "agent_id": agent_id,
                    "project_id": project_id,
                    "agent_type": session.metadata.get("agent_type", "unknown"),
                    "state": session.state.value,
                    "created_at": session.created_at.isoformat(),
                    "last_active": session.last_active_at.isoformat()
                    if session.last_active_at
                    else None,
                    "error_count": session.error_count,
                    "is_complete": session.is_complete,
                    "completion_reason": session.completion_reason,
                }
        return result

    # _update_project_agent_registry method removed - project registry eliminated

    async def _log_model_configuration(
        self, session: AgentSession, agent_info: Any, name: str | None
    ) -> None:
        """Log model configuration for transparency."""
        # Note: agent_info and name are passed but currently not used
        # They're part of the standard interface for system registration

        # Extract model configuration from ai_loop
        model_name = None
        generation_params: dict[str, Any] = {}

        if session.agent.config and hasattr(session.agent.config, "model_name"):
            model_name = session.agent.config.model_name

        if session.agent.config and hasattr(session.agent.config, "generation_params"):
            generation_params = session.agent.config.generation_params or {}

        # Agent logs its own model configuration
        if hasattr(session.agent, "_log_model_config"):
            session.agent._log_model_config(
                model_name=model_name or "unknown",
                provider="openrouter",
                temperature=generation_params.get("temperature", 0.7),
                max_tokens=generation_params.get("max_tokens"),
            )

    async def _send_notification(self, method: str, params: dict[str, Any]) -> None:
        """Send notification via WebSocket if callback is available."""
        if self._notification_callback:
            try:
                await self._notification_callback(method, params)
            except Exception as e:
                logger.warning(f"Failed to send notification {method}: {e}")


# Global agent manager instance
_agent_manager: AgentManager | None = None


def get_agent_manager() -> AgentManager | None:
    """Get the current agent manager instance."""
    return _agent_manager


def set_agent_manager(manager: AgentManager) -> None:
    """Set the global agent manager instance."""
    global _agent_manager
    _agent_manager = manager
