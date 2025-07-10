"""
Agent Manager for managing agent lifecycle.

This module manages agent creation, destruction, and mail-based activation.
Agents have two states: ACTIVE (processing) and IDLE (waiting for mail).
"""

import asyncio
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
        self.mailbox.set_agent_wake_handler(self._wake_agent_if_idle)

        # MLflow will be initialized separately for M-Brain agents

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

        # Check M-brain registry first
        mbrain_config = self.mbrain_registry.get_config(agent_type)
        if mbrain_config:
            return await self._create_mbrain_agent(
                project_id=project_id,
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
        project_id: str,
        agent_id: str,
        mbrain_config: Any,  # MBrainConfig
        template_vars: dict[str, Any] | None = None,
        instance_id: str | None = None,
    ) -> AgentSession:
        """Create a new M-brain agent."""
        from mind_swarm.agent.mbrain import MBrainExecutor
        from mind_swarm.communication.mailbox import make_email_address

        # Create M-brain executor
        runtime_paths = self.config.get("runtime_paths", [])
        executor = MBrainExecutor(
            mbrain_config=mbrain_config,
            project_id=project_id,
            agent_id=agent_id,
            runtime_paths=runtime_paths,
            api_key=self.config.get("openrouter_api_key", ""),
        )

        # Setup the executor (initializes state, journal, channel, brains)
        await executor.setup()

        # Create a minimal session for registry tracking
        # M-brain agents don't use traditional Agent class
        metadata = {
            "email": make_email_address(agent_id, project_id),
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
        placeholder_context = AgentContext(agent_id=agent_id, project_id=project_id)
        placeholder_ai_loop = AILoop(
            config={},
            ai_service=None,  # M-brain doesn't use traditional AI service
            agent_context={"agent_id": agent_id, "project_id": project_id},
        )

        session = AgentSession(
            agent_id=agent_id,
            agent_type=mbrain_config.id,
            project_id=project_id,
            agent=executor,  # type: ignore # TODO: Refactor AgentSession to support M-brain agents
            ai_loop=placeholder_ai_loop,
            context=placeholder_context,
            state=AgentState.IDLE,
            metadata=metadata,
            enhancement=None,
        )

        # Register in project sessions
        if project_id not in self.sessions:
            self.sessions[project_id] = {}
        self.sessions[project_id][agent_id] = session

        # Register mailbox
        mailbox = get_mailbox()
        mailbox.register_mailbox(
            email_address=metadata["email"],
            agent_id=agent_id,
            project_id=project_id,
            metadata={
                "agent_type": mbrain_config.id,
                "is_mbrain": True,
                "created_at": datetime.now(timezone.utc),
            },
        )

        logger.info(
            f"Created M-brain agent {agent_id} of type {mbrain_config.id} in project {project_id}"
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

        # Check if this is an M-brain agent
        if session.metadata.get("is_mbrain"):
            # M-brain agents have their own execution model
            executor = session.metadata.get("mbrain_executor")
            if executor:
                # Check mail just like traditional agents do
                mailbox = get_mailbox()

                # Run synchronous check_mail in thread pool to avoid blocking event loop
                import asyncio

                loop = asyncio.get_event_loop()
                messages = await loop.run_in_executor(
                    None, mailbox.check_mail, email_address
                )

                if not messages:
                    logger.warning(
                        f"Wake called but no unread mail for M-brain agent {email_address}"
                    )
                    session.state = AgentState.IDLE
                    await sync_agent_state(session)
                    return

                # Format the mail messages for the M-brain agent
                # Just like traditional agents get their mail formatted
                formatted_messages = []
                for mail in messages[:10]:  # Limit to 10 like traditional agents
                    message_info: dict[str, Any] = {
                        "message_id": mail.message_id,
                        "from": mail.from_address,
                        "to": mail.to_address,
                        "subject": mail.subject,
                        "body": str(mail.body),
                        "timestamp": mail.timestamp.isoformat()
                        if mail.timestamp
                        else None,
                        "priority": mail.priority.value
                        if hasattr(mail.priority, "value")
                        else str(mail.priority),
                        "in_reply_to": mail.in_reply_to,
                    }
                    if mail.metadata:
                        message_info["metadata"] = mail.metadata
                    formatted_messages.append(message_info)

                # Create initial message that includes all the mail
                import json

                mail_content = json.dumps(
                    {
                        "type": "mail_batch",
                        "messages": formatted_messages,
                        "count": len(messages),
                        "total_unread": len(messages),
                    },
                    indent=2,
                )

                # Process wake with the formatted mail batch
                try:
                    await executor.process_wake_with_mail(mail_content)
                    logger.info(
                        f"M-brain agent {email_address} processed {len(messages)} messages"
                    )

                    # M-brain agents handle their own replies through tools
                    # No need to send replies here

                except Exception as e:
                    logger.error(
                        f"M-brain agent {email_address} failed to process mail: {e}",
                        exc_info=True,
                    )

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
