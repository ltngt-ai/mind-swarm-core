"""
Agent Manager for managing agent lifecycle.

This module manages agent creation, destruction, and mail-based activation.
Agents have two states: ACTIVE (processing) and IDLE (waiting for mail).
"""

import asyncio
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mind_swarm.agent import Agent, AgentSession, AgentState
from mind_swarm.agent.ai_execution.ai_loop_manager import AILoopManager
from mind_swarm.agent.creation import (
    create_agent_config,
    create_agent_session,
    create_minimal_agent_context,
    register_agent_in_systems,
    validate_agent_creation_params,
)
from mind_swarm.agent.lifecycle import (
    agent_processor,
    check_and_wake_agent_if_mail_exists,
    check_context_policy,
    get_wake_prompts,
    pause_agent,
    process_wake_iteration,
    resume_agent,
    should_wake_agent,
    sync_agent_state,
)
from mind_swarm.agent.registry import AgentRegistry
from mind_swarm.agent.template_registry import AgentTemplateRegistry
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

        # Agent registry - now loads from runtime
        runtime_paths = self.config.get("runtime_paths", [])
        if not runtime_paths:
            logger.warning(
                "No runtime paths configured, agent types won't be available"
            )
            runtime_paths = []

        self.agent_registry = AgentRegistry(runtime_paths)
        logger.info(
            f"Loaded {len(self.agent_registry._agent_types)} agent types from runtime"
        )

        self.template_registry = AgentTemplateRegistry(self.agent_registry)

        # Initialize M-brain registry
        from mind_swarm.agent.mbrain import get_mbrain_registry

        self.mbrain_registry = get_mbrain_registry()
        if runtime_paths:
            self.mbrain_registry.set_runtime_path(Path(runtime_paths[0]))
            self.mbrain_registry.load_from_runtime()
            logger.info(
                f"Loaded {len(self.mbrain_registry.list_configs())} M-brain types from runtime"
            )

            # Check for ID conflicts between traditional and M-brain agents
            self._validate_no_id_conflicts()

        self.tool_registry = get_tool_registry()

        # Runtime loader for hot reload support
        self.runtime_loader: Any | None = None

        # Load tools from runtime system
        self.runtime_loader = load_runtime_tools(self.config, self.tool_registry)

        logger.info(
            f"Tool registry initialized with {self.tool_registry.get_available_tool_count()} available tools"
        )

        # AI Loop Manager - initialize with config that includes API key
        # The AILoopManager expects openrouter config in default_config
        ai_loop_config = {
            "openrouter": {
                "api_key": self.config.get("openrouter_api_key", ""),
            }
        }
        self.ai_loop_manager = AILoopManager(ai_loop_config)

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

        # Store original wake handler and set new one for the mailbox
        original_wake_handler = self._wake_agent_if_idle
        self._mbrain_sleep_wake_manager.set_mail_wake_handler(original_wake_handler)

        logger.info("M-Brain sleep/wake system initialized")

    def _validate_no_id_conflicts(self) -> None:
        """Validate that ALL agent IDs are unique across all registries."""
        all_ids: dict[str, list[str]] = {}

        # Collect traditional agent IDs
        for info in self.agent_registry.list_agent_types():
            agent_id = info.agent_type
            if agent_id in all_ids:
                all_ids[agent_id].append("traditional")
            else:
                all_ids[agent_id] = ["traditional"]

        # Collect M-brain agent IDs
        for agent_id in self.mbrain_registry.list_configs().keys():
            if agent_id in all_ids:
                all_ids[agent_id].append("mbrain")
            else:
                all_ids[agent_id] = ["mbrain"]

        # Find ANY duplicates
        duplicates = {
            id: sources for id, sources in all_ids.items() if len(sources) > 1
        }

        if duplicates:
            error_details = []
            for agent_id, sources in duplicates.items():
                error_details.append(f"'{agent_id}' exists in: {', '.join(sources)}")

            error_msg = (
                "FATAL: Duplicate agent IDs detected! Agent IDs must be globally unique.\n"
                "Duplicates found:\n"
                + "\n".join(f"  - {detail}" for detail in error_details)
                + "\n"
                "This will cause unpredictable behavior. Fix immediately!"
            )
            logger.error(error_msg)
            raise ValueError(error_msg)

        logger.info(
            f"Agent ID validation passed. Total unique IDs: {len(all_ids)} "
            f"(Traditional: {sum(1 for v in all_ids.values() if 'traditional' in v)}, "
            f"M-brain: {sum(1 for v in all_ids.values() if 'mbrain' in v)})"
        )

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

    async def create_agent(
        self,
        project_id: str,
        agent_type: str | None = None,
        agent_id: str | None = None,
        instance_id: str | None = None,
        template_vars: dict[str, Any] | None = None,
    ) -> AgentSession:
        """Create a new agent with specified configuration.

        DEPRECATED: This method is deprecated and will be removed in a future version.
        Projects are being replaced by subspaces. Use create_mbrain_in_subspace() instead.
        """
        warnings.warn(
            "create_agent() is deprecated and will be removed in a future version. "
            "Projects are being replaced by subspaces. Use create_mbrain_in_subspace() instead.",
            DeprecationWarning,
            stacklevel=2,
        )

        # Validate and get agent_id
        agent_id = validate_agent_creation_params(
            project_id, agent_type, agent_id, instance_id
        )

        # At this point, we need agent_type to be set
        if agent_type is None:
            raise ValueError("agent_type is required")

        # Check if agent already exists
        if project_id in self.sessions and agent_id in self.sessions[project_id]:
            raise ValueError(f"Agent {agent_id} already exists in project {project_id}")

        # Check M-brain registry first
        mbrain_config = self.mbrain_registry.get_config(agent_type)
        if mbrain_config:
            # For backward compatibility, use project_id as subspace_name
            return await self._create_mbrain_agent(
                subspace_name=project_id,
                agent_id=agent_id,
                mbrain_config=mbrain_config,
                template_vars=template_vars,
                instance_id=instance_id,
            )

        # Get traditional agent template
        agent_info = self.agent_registry.get_agent_type(agent_type)
        if not agent_info:
            raise ValueError(f"Unknown agent type: {agent_type}")

        # Create minimal agent context - agent will load its own prompt
        context = create_minimal_agent_context(
            agent_id,
            project_id,
            agent_info,
            template_vars,
        )

        # Create AI loop with template_vars for context
        if template_vars is None:
            template_vars = {}
        template_vars["agent_type"] = agent_type

        ai_loop = self.ai_loop_manager.get_or_create_ai_loop(
            agent_id=agent_id,
            agent_config=None,
            fallback_config=dict(agent_info.ai_config) if agent_info.ai_config else {},
            project_id=project_id,
            template_vars=template_vars,
        )

        # Create agent config
        system_prompt = context.get_system_prompt() or ""
        agent_config = create_agent_config(agent_info, system_prompt, ai_loop)

        # Create traditional agent (M-Brain agents will be handled separately)
        runtime_paths = self.config.get("runtime_paths", [])

        agent = Agent(
            config=agent_config,
            context=context,
            ai_loop=ai_loop,
            agent_registry_info=agent_info,
            runtime_paths=runtime_paths,
        )

        # Set mailbox service for dynamic prompt updates
        agent.set_mailbox_service(self.mailbox)

        # Create agent session (ai_loop is None for M-Brain agents)
        session = create_agent_session(
            agent_id, agent_info, project_id, agent, ai_loop, context, instance_id
        )

        # Register agent in systems
        await register_agent_in_systems(
            session,
            agent_info,
            template_vars.get("name") if template_vars else None,
            self.mailbox,
            self._update_project_agent_registry,
            self._log_model_configuration,
        )

        # Store the session
        if project_id not in self.sessions:
            self.sessions[project_id] = {}
        self.sessions[project_id][agent_id] = session

        # Initialize agent's prompt
        await agent.initialize_prompt()
        logger.debug(f"Initialized prompt for agent {agent_id}")

        # Agent will self-register for hot reload if available

        # Start the agent processor
        session.background_task = asyncio.create_task(agent_processor(session))
        self._background_tasks.add(session.background_task)

        # Agent will log its own creation
        agent.log_awakening("Agent created and starting")

        logger.info(
            f"Created agent {agent_id} of type {agent_info.agent_type} in project {project_id}"
        )

        return session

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

    async def stop_agent(self, agent_identifier: str) -> None:
        """Stop an agent by email address or agent_id@project_id."""
        session = self._resolve_agent_session(agent_identifier)
        if not session:
            logger.warning(f"Agent not found: {agent_identifier}")
            return

        # Mark agent as stopped
        session.state = AgentState.STOPPED
        await sync_agent_state(session)

        # Cancel background task
        if session.background_task:
            session.background_task.cancel()

        # Remove from sessions
        if (
            session.project_id in self.sessions
            and session.agent_id in self.sessions[session.project_id]
        ):
            del self.sessions[session.project_id][session.agent_id]

        # Remove empty project entries
        if not self.sessions[session.project_id]:
            del self.sessions[session.project_id]

        logger.info(f"Stopped agent {session.agent_id}")

    async def pause_agent(
        self,
        agent_id: str,
        project_id: str,
        reason: str = "Maintenance",
    ) -> bool:
        """Pause an agent for maintenance operations."""
        session = self._resolve_agent_session(make_email_address(agent_id, project_id))
        if not session:
            logger.warning(f"Agent {agent_id}@{project_id} not found")
            return False

        return await pause_agent(session, reason, self._send_notification)

    async def resume_agent(self, agent_id: str, project_id: str) -> bool:
        """Resume a paused agent."""
        session = self._resolve_agent_session(make_email_address(agent_id, project_id))
        if not session:
            logger.warning(f"Agent {agent_id}@{project_id} not found")
            return False

        return await resume_agent(session, self._send_notification)

    async def mark_agent_complete(self, email_address: str, reason: str) -> None:
        """Mark an agent as complete."""
        session = self._resolve_agent_session(email_address)
        if not session:
            logger.warning(f"Agent not found: {email_address}")
            return

        session.is_complete = True
        session.completion_reason = reason
        await sync_agent_state(session)

        # Agent should log its own completion
        if hasattr(session.agent, "log_completion"):
            session.agent.log_completion(reason)

        logger.info(f"Marked agent {email_address} as complete: {reason}")

    async def check_context_policy(self, agent_id: str, project_id: str) -> None:
        """Check if an agent's context should be reset based on its policy."""
        session = self._resolve_agent_session(make_email_address(agent_id, project_id))
        if session:
            await check_context_policy(session)

    async def _wake_agent_if_idle(self, email_address: str) -> None:
        """Wake an agent if it's idle and has mail."""
        session = self._resolve_agent_session(email_address)
        if not session:
            logger.warning(f"Agent not found for wake request: {email_address}")
            return

        # Check if agent should be woken
        should_wake, reason = should_wake_agent(session)
        if not should_wake:
            logger.debug(f"Not waking agent {email_address}: {reason}")
            return

        logger.info(f"Waking agent '{email_address}' due to mail")

        # Transition to ACTIVE
        session.state = AgentState.ACTIVE
        await sync_agent_state(session)

        # Check if this is an M-brain agent
        if session.metadata.get("is_mbrain"):
            # M-brain agents have their own execution model
            executor = session.metadata.get("mbrain_executor")
            if executor:
                await executor.process_wake()

                # Return to idle state
                session.state = AgentState.IDLE
                await sync_agent_state(session)
            return

        # Traditional agent wake process
        # Agent will log its own awakening
        if hasattr(session.agent, "log_awakening"):
            session.agent.log_awakening("Woken by mail")

        # Get wake prompts (now async to include mail check)
        wake_prompt, continuation_prompt = await get_wake_prompts(session)

        # Process wake iterations
        iteration = 0
        current_prompt = wake_prompt

        while iteration < MAX_WAKE_ITERATIONS:
            should_continue, next_prompt = await process_wake_iteration(
                session, current_prompt, iteration
            )

            if not should_continue:
                break

            iteration += 1
            if next_prompt == "continuation":
                current_prompt = continuation_prompt
            else:
                current_prompt = next_prompt

        if iteration >= MAX_WAKE_ITERATIONS:
            logger.warning(
                f"Agent {email_address} hit max wake iterations ({MAX_WAKE_ITERATIONS})"
            )
            session.state = AgentState.IDLE
            await sync_agent_state(session)

        # Final race condition check
        check_and_wake_agent_if_mail_exists(email_address)

    def get_agent_states(self) -> dict[str, dict[str, Any]]:
        """Get the current state of all agents."""
        result = {}
        for project_id, project_sessions in self.sessions.items():
            for agent_id, session in project_sessions.items():
                email = make_email_address(agent_id, project_id)
                result[email] = {
                    "agent_id": agent_id,
                    "project_id": project_id,
                    "agent_type": session.agent_type,
                    "state": session.state.value,
                    "created_at": session.created_at.isoformat(),
                    "last_active": session.last_active.isoformat(),
                    "error_count": session.error_count,
                    "is_complete": session.is_complete,
                    "completion_reason": session.completion_reason,
                }
        return result

    async def _update_project_agent_registry(
        self, session: AgentSession, agent_info: Any
    ) -> None:
        """Update project agent registry with new agent."""
        try:
            from mind_swarm.services.project_service import ProjectService
            from mind_swarm.services.service_registry import get_service_registry

            project_service = get_service_registry().get(ProjectService)
            if not project_service:
                logger.debug(
                    f"No project service available for agent registry update {session.agent_id}"
                )
                return

            # Get agent type
            agent_type = session.metadata.get("agent_type", agent_info.agent_type)

            # Build agent data
            agent_data = {
                "agent_id": session.agent_id,
                "agent_type": agent_type,
                "created_at": (
                    session.created_at.isoformat()
                    if session.created_at
                    else datetime.now(timezone.utc).isoformat()
                ),
                "state": session.state.value,
                "template_id": session.metadata.get("template_id", agent_type),
                "instance_id": session.metadata.get("instance_id", session.agent_id),
                "is_complete": session.is_complete,
                "completion_reason": session.completion_reason,
                "error_count": session.error_count,
            }

            # Add template_vars if available (needed for resurrection)
            if (
                hasattr(session.context, "template_vars")
                and session.context.template_vars
            ):
                agent_data["template_vars"] = session.context.template_vars

            # Update the project registry
            project_service.update_agent_registry(
                session.project_id, agent_type, agent_data
            )

            logger.debug(
                f"Updated project registry for agent {session.agent_id} type {agent_type}"
            )

        except Exception as e:
            # Don't fail the operation if registry update fails
            logger.warning(
                f"Failed to update project registry for {session.agent_id}: {e}"
            )

    async def _log_model_configuration(
        self, session: AgentSession, agent_info: Any, name: str | None
    ) -> None:
        """Log model configuration for transparency."""
        # Note: agent_info and name are passed but currently not used
        # They're part of the standard interface for system registration

        # Extract model configuration from ai_loop
        model_name = None
        generation_params = {}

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
