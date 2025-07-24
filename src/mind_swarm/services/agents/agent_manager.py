"""
Agent Manager for managing agent lifecycle.

This module manages agent creation, destruction, and mail-based activation.
Agents have two states: ACTIVE (processing) and IDLE (waiting for mail).
"""

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mind_swarm.services.subspace_service import SubspaceService

from mind_swarm.agent.session import AgentSession, AgentState

# Legacy agent imports removed - using M-brain only architecture
from mind_swarm.communication.mailbox import (
    get_mailbox,
    make_email_address,
    parse_email_address,
)
from mind_swarm.core.logging import get_logger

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

        # M-brains use tools from mbrain_modules, not legacy tool system
        self.runtime_loader: Any | None = None

        # AI Loop Manager removed - M-brain only architecture

        # Mailbox
        self.mailbox = get_mailbox()

        # Hot reload not used with simplified M-brain architecture
        # M-brains load modules dynamically from mbrain_modules

        # AGENT PATTERN: Register ourselves as the wake handler
        # ONLY the mailbox can wake agents, and it calls us to do it

        # Initialize M-Brain sleep/wake system
        self._mbrain_sleep_wake_manager: Any = None
        self._initialize_mbrain_sleep_wake_system()

        # MLflow will be initialized separately for M-Brain agents

        logger.info("Agent manager initialized with agent-first architecture")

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

    async def load_existing_agents(self) -> None:
        """Load and register mailboxes for existing agents after server restart.

        This scans for agent state files and re-registers their mailboxes
        so they can receive mail after a server restart.
        """
        logger.info("Loading existing agents and registering mailboxes...")

        from pathlib import Path

        from mind_swarm.core.settings import get_settings

        settings = get_settings()
        loaded_count = 0

        # Scan both system and user directories
        home_dir = Path.home()
        search_paths = [
            # System subspaces
            Path(settings.subspaces_dir).expanduser(),
            # User directories
            home_dir / "mind-swarm-test" / "subspaces",
            home_dir / "mind-swarm-demo" / "subspaces",
        ]

        # Also check for dynamic user directories
        for path in home_dir.iterdir():
            if (
                path.is_dir()
                and path.name.startswith("mind-swarm-")
                and path.name != "mind-swarm-core"
            ):
                user_subspaces = path / "subspaces"
                if user_subspaces.exists() and user_subspaces not in search_paths:
                    search_paths.append(user_subspaces)

        for subspaces_dir in search_paths:
            if not subspaces_dir.exists():
                continue

            logger.debug(f"Scanning for agents in: {subspaces_dir}")

            # Look for agent state files (M-brain uses state.json)
            for state_file in subspaces_dir.rglob("state.json"):
                try:
                    # Extract subspace and agent ID from path
                    # Path format: .../subspaces/{subspace_name}/home/{agent_id}/state.json
                    parts = state_file.parts
                    if "subspaces" in parts and "home" in parts:
                        subspace_idx = parts.index("subspaces")
                        home_idx = parts.index("home")
                        if home_idx == subspace_idx + 2:  # Correct structure
                            subspace_name = parts[subspace_idx + 1]
                            agent_id = parts[home_idx + 1]

                            # Register the mailbox
                            email = make_email_address(agent_id, subspace_name)
                            self.mailbox.register_mailbox(
                                email_address=email,
                                agent_id=agent_id,
                                project_id=subspace_name,
                                metadata={
                                    "loaded_on_startup": True,
                                    "state_file": str(state_file),
                                },
                            )
                            loaded_count += 1
                            logger.info(
                                f"Registered mailbox for existing agent: {email}"
                            )

                except Exception as e:
                    logger.error(f"Failed to load agent from {state_file}: {e}")

        logger.info(f"Loaded and registered {loaded_count} existing agent mailboxes")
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
        """Start the agent manager and load existing agents."""
        if self._running:
            logger.warning("Agent manager already running")
            return

        self._running = True

        # Load existing agents and register their mailboxes
        await self.load_existing_agents()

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
        subspace_service: "SubspaceService | None" = None,
    ) -> AgentSession:
        """Create a new M-brain agent."""
        from mind_swarm.agent.mbrain import MBrainExecutor

        # Create M-brain executor
        from mind_swarm.agent.memory.hierarchical_memory import HierarchicalMemory
        from mind_swarm.communication.mailbox import make_email_address

        # Get runtime paths from config
        runtime_paths_config = self.config.get("runtime_paths", [])
        runtime_path_objs = (
            [Path(p) for p in runtime_paths_config] if runtime_paths_config else None
        )

        executor = MBrainExecutor(
            mbrain_config=mbrain_config,
            hierarchical_memory=HierarchicalMemory(),
            runtime_paths=runtime_path_objs,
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

        # Store template_vars in agent_context for tool access
        if template_vars and executor.state:
            logger.info(
                f"BEFORE setting agent_context for {agent_id}: {executor.state.agent_context}"
            )
            executor.state.agent_context["template_vars"] = template_vars
            logger.info(
                f"AFTER setting agent_context for {agent_id}: {executor.state.agent_context}"
            )
            logger.info(
                f"Stored template_vars in agent_context for {agent_id}: {list(template_vars.keys())}"
            )
        else:
            logger.warning(
                f"Could not store template_vars: template_vars={bool(template_vars)}, has_state={executor.state is not None}"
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

        # Create session for M-brain compatibility
        session = AgentSession(
            agent_id=agent_id,
            project_id=subspace_name,
            agent=executor,  # M-brain executor
            state=AgentState.IDLE,
            metadata=metadata,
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
            from mind_swarm.agent.mbrain.mbrain_lifecycle import get_lifecycle_manager
            from mind_swarm.services.service_registry import get_service_registry
            from mind_swarm.services.subspace_service import SubspaceService

            # Use provided subspace_service or get from registry
            if not subspace_service:
                registry = get_service_registry()
                subspace_service = registry.get(SubspaceService)

            if subspace_service:
                agent_home_path = str(
                    await subspace_service.get_agent_home_path(subspace_name, agent_id)
                )
            else:
                # Fallback to system settings if service not available
                from mind_swarm.core.settings import get_settings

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

        # Save initial state immediately for persistence
        try:
            if executor.state:
                from mind_swarm.agent.mbrain.mbrain_state_persistence import (
                    MBrainStatePersistence,
                )

                # Use the same subspace_service (provided or from registry)
                if subspace_service:
                    agent_home_path = str(
                        await subspace_service.get_agent_home_path(
                            subspace_name, agent_id
                        )
                    )
                else:
                    # Fallback to system settings if service not available
                    from mind_swarm.core.settings import get_settings

                    settings = get_settings()
                    subspaces_dir = Path(settings.subspaces_dir).expanduser()
                    agent_home_path = str(
                        subspaces_dir / subspace_name / "home" / agent_id
                    )

                # Save state
                persistence = MBrainStatePersistence(agent_home_path)
                await persistence.save_state(executor.state)
                logger.info(f"Saved initial state for M-brain agent {agent_id}")
        except Exception as e:
            logger.error(f"Failed to save initial state for agent {agent_id}: {e}")
            # Don't fail agent creation if state save fails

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
        subspace_service: "SubspaceService | None" = None,
    ) -> AgentSession:
        """Create a new M-brain agent in a subspace.

        This is the new preferred method for creating agents.

        Args:
            subspace_name: Name of the subspace
            agent_id: Unique agent identifier
            mbrain_type: Type of M-brain agent to create
            template_vars: Optional template variables
            instance_id: Optional instance identifier
            subspace_service: Optional SubspaceService instance to use for subspace operations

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
            subspace_service=subspace_service,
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

    async def get_agent_config_by_email(
        self, agent_email: str
    ) -> dict[str, Any] | None:
        """Get agent configuration by email address.

        Args:
            agent_email: Agent email address (e.g., 'user-ea7c88b1@system.server.mind-swarm.ai')

        Returns:
            Dictionary with agent configuration including:
            - agent_type: The agent type ID (from shared_rom.mbrain_type)
            - ai_config: The AI configuration (model from state.json, plus defaults)
            - agent_id: The agent ID
            - subspace_name: The subspace name

        Returns None if agent not found.
        """
        try:
            # Parse email to get agent_id and subspace
            from mind_swarm.communication import parse_email_address

            agent_id, subspace_name = parse_email_address(agent_email)

            # Get the agent state from subspace storage
            from mind_swarm.services.service_registry import get_service_registry
            from mind_swarm.services.subspace_service import SubspaceService

            registry = get_service_registry()
            subspace_service = registry.get(SubspaceService)

            if not subspace_service:
                logger.error("SubspaceService not available")
                return None

            # Get agent state file from subspace
            agent_home = await subspace_service.get_agent_home_path(
                subspace_name, agent_id
            )
            state_file = Path(agent_home) / "state.json"

            if state_file.exists():
                import json

                with open(state_file) as f:
                    state = json.load(f)

                # Get agent type from shared_rom.mbrain_type
                agent_type = None
                if "shared_rom" in state and isinstance(state["shared_rom"], dict):
                    agent_type = state["shared_rom"].get("mbrain_type")

                if not agent_type:
                    logger.warning(f"No mbrain_type in shared_rom for {agent_email}")
                    return None

                # Get model name directly from state
                model_name = state.get("model_name")

                # Build AI config from state data
                # TODO: Currently hardcoding provider to openrouter, should be stored in state
                ai_config = {
                    "model": model_name,
                    "provider": "openrouter",  # Hardcoded for now - should be in state
                    "temperature": 0.1,  # Default temperature
                    "max_tokens": 4096,  # Default max tokens
                }

                # Try to get default config from agent type registry for other settings
                from mind_swarm.agent.mbrain import get_mbrain_registry

                mbrain_registry = get_mbrain_registry()
                mbrain_config = mbrain_registry.get_config(agent_type)

                if mbrain_config and mbrain_config.default_ai_config:
                    # Override with any settings from the agent type config
                    ai_config.update(mbrain_config.default_ai_config)
                    # But keep the model from state as it's the actual one being used
                    ai_config["model"] = model_name

                return {
                    "agent_id": agent_id,
                    "subspace_name": subspace_name,
                    "agent_type": agent_type,
                    "ai_config": ai_config,
                    "model_name": model_name,
                }
            else:
                logger.info(
                    f"No state file found for agent {agent_email} at {state_file}"
                )
                return None

        except Exception as e:
            logger.error(f"Failed to get agent config for {agent_email}: {e}")
            return None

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
