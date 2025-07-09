"""
Agent Manager for managing agent lifecycle.

This module manages agent creation, destruction, and mail-based activation.
Agents have two states: ACTIVE (processing) and IDLE (waiting for mail).
"""

import asyncio
import os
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


async def _create_mbrain_agent(
    agent_id: str,
    project_id: str,
    agent_type: str,
    agent_info: Any,
    agent_config: Any,
    context: Any,
    runtime_paths: list[str] | list[Path],
    template_vars: dict[str, Any] | None = None,
) -> "Agent":
    """Create an M-Brain agent with multiple specialized brains.

    This helper function handles the complex setup of M-Brain agents,
    including brain configuration, pipeline creation, and AI loop setup.

    Args:
        agent_id: The agent's unique identifier
        project_id: The project ID
        agent_type: The type of agent
        agent_info: Agent registry information
        agent_config: Agent configuration
        context: Agent context
        runtime_paths: Runtime paths for loading resources
        template_vars: Optional template variables

    Returns:
        Configured MBrainAgent instance
    """
    from mind_swarm.agent.ai_execution.ai_config import AIExecutionConfig
    from mind_swarm.agent.mbrain import (
        BrainConfig,
        BrainDSPyAILoop,
        BrainRole,
        MBrainAgent,
        MBrainConfig,
        create_brain_pipeline,
        create_brain_pipeline_from_config,
    )

    # Parse M-Brain config
    logger.info(f"Creating M-Brain agent with config: {agent_info.mbrain_config}")

    # Create brain configs and AI loops
    brain_configs = {}
    brain_ai_loops: dict[BrainRole, Any] = {}  # Will hold BrainDSPyAILoop instances

    for _, brain_cfg in agent_info.mbrain_config.get("brains", {}).items():
        # Create brain config
        brain_config = BrainConfig(
            role=BrainRole(brain_cfg["role"]),
            model_id=brain_cfg.get(
                "model_id", agent_info.ai_config.get("model", "gpt-3.5-turbo")
            ),
            temperature=brain_cfg.get("temperature", 0.7),
            max_context_tokens=brain_cfg.get("max_context_tokens", 32000),
            pipeline_type=brain_cfg.get("pipeline_type", "standard"),
            wake_priority=brain_cfg.get("wake_priority", 50),
            shares_monologue=brain_cfg.get("shares_monologue", False),
            can_wake_others=brain_cfg.get("can_wake_others", False),
            tool_sets=brain_cfg.get("tool_sets", None),  # Brain-specific tool sets
            static_memory=brain_cfg.get(
                "static_memory", {}
            ),  # Static memory configuration
        )
        brain_configs[brain_config.role] = brain_config

        # Create pipeline for this brain
        if "pipeline" in brain_cfg:
            pipeline_config = {
                "role": brain_cfg["role"],
                "modules": brain_cfg["pipeline"].get("modules", []),
                "include_standard": brain_cfg["pipeline"].get("include_standard", []),
            }
            pipeline = create_brain_pipeline_from_config(pipeline_config)
        else:
            # Use default pipeline for role
            pipeline = create_brain_pipeline(brain_config.role)

        # Get API key based on provider
        provider = brain_cfg.get("provider", "openai")
        if provider == "openai":
            api_key = os.environ.get("OPENAI_API_KEY", "")
        elif provider == "anthropic":
            api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        elif provider == "google":
            api_key = os.environ.get(
                "GOOGLE_API_KEY", os.environ.get("OPENROUTER_API_KEY", "")
            )
        else:
            api_key = os.environ.get("OPENROUTER_API_KEY", "")

        # Create AI config for this brain
        brain_ai_config = AIExecutionConfig(
            provider=provider,
            model_id=brain_config.model_id,
            temperature=brain_config.temperature,
            max_tokens=brain_cfg.get("max_tokens", 2000),
            api_key=api_key,
        )

        # Create AI loop for this brain
        brain_context = {
            "agent_id": agent_id,
            "brain_role": brain_config.role.value,
            "project_id": project_id,
            "agent_type": agent_type,
        }
        # Add template vars to brain context
        if template_vars:
            brain_context.update(template_vars)

        brain_ai_loop = BrainDSPyAILoop(
            config=brain_ai_config,
            ai_service=None,  # Will be set by the AI loop internally
            agent_context=brain_context,
            pipeline=pipeline,
        )
        brain_ai_loops[brain_config.role] = brain_ai_loop

    # Create MBrainConfig with all brain configs
    mbrain_config = MBrainConfig(
        brains=brain_configs,
        max_feedback_loops=agent_info.mbrain_config.get("max_feedback_loops", 3),
        share_narrative_log=agent_info.mbrain_config.get("share_narrative_log", True),
        memory_size_limit=agent_info.mbrain_config.get("memory_size_limit", 10),
    )

    # Create M-Brain agent
    agent = MBrainAgent(
        config=agent_config,
        context=context,
        mbrain_config=mbrain_config,
        brain_ai_loops=brain_ai_loops,
        agent_registry_info=agent_info,
        runtime_paths=[Path(p) if isinstance(p, str) else p for p in runtime_paths]
        if runtime_paths
        else None,
    )
    logger.info(f"Created M-Brain agent {agent_id} with {len(brain_ai_loops)} brains")

    return agent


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

        self.tool_registry = get_tool_registry()

        # Runtime loader for hot reload support
        self.runtime_loader: Any | None = None

        # Load tools from runtime system
        self.runtime_loader = load_runtime_tools(self.config, self.tool_registry)

        logger.info(
            f"Tool registry initialized with {self.tool_registry.get_available_tool_count()} available tools"
        )

        # AI Loop Manager - initialize with empty config dict
        # The config will come from agent definitions, not from runtime paths
        self.ai_loop_manager = AILoopManager({})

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
        self.mailbox.set_agent_wake_handler(self._wake_agent_if_idle)

        # Initialize MLflow for M-Brain tracking if configured
        from mind_swarm.agent.mbrain.mlflow_integration import (
            configure_mlflow_for_mbrain,
        )

        configure_mlflow_for_mbrain(self.config)

    def _resolve_agent_session(self, email_address: str) -> AgentSession | None:
        """Resolve an email address to its session.

        Args:
            email_address: Email like 'agent-51@project.local.mind-swarm.ai'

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
        logger.info("Agent manager started")

    async def stop(self) -> None:
        """Stop all agents and cleanup."""
        self._running = False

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
        """Create a new agent with specified configuration."""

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

        # Get agent template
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
        # Pass use_dspy_loop flag and agent_type in template_vars
        logger.info(f"Agent {agent_id} use_dspy_loop: {agent_info.use_dspy_loop}")
        logger.info(f"Agent {agent_id} use_mbrain: {agent_info.use_mbrain}")
        logger.info(
            f"Agent {agent_id} has mbrain_config: {agent_info.mbrain_config is not None}"
        )
        if template_vars is None:
            template_vars = {}
        template_vars["agent_type"] = agent_type
        if agent_info.use_dspy_loop:
            template_vars["use_dspy_loop"] = True
            logger.info(f"Set use_dspy_loop flag in template_vars for {agent_id}")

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

        # Create the agent (M-Brain or regular)
        runtime_paths = self.config.get("runtime_paths", [])

        if agent_info.use_mbrain and agent_info.mbrain_config:
            # Create M-Brain agent using helper function
            agent = await _create_mbrain_agent(
                agent_id=agent_id,
                project_id=project_id,
                agent_type=agent_type,
                agent_info=agent_info,
                agent_config=agent_config,
                context=context,
                runtime_paths=runtime_paths,
                template_vars=template_vars,
            )
        else:
            # Create regular agent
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
