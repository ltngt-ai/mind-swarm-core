"""
Agent Manager for managing agent lifecycle.

This module manages agent creation, destruction, and mail-based activation.
Agents have two states: ACTIVE (processing) and IDLE (waiting for mail).
"""

import asyncio
import pathlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from mind_swarm.context.agent_context import AgentContext
from mind_swarm.core.communication.mail_result import MailError, MailSuccess
from mind_swarm.core.communication.mailbox import (
    Mail,
    MessagePriority,
    get_mailbox,
    make_email_address,
    parse_email_address,
)
from mind_swarm.core.logging import get_logger, get_narrative_logger
from mind_swarm.core.model_capabilities import has_quirk
from mind_swarm.services.agents.agent import Agent

# Legacy prompt system removed - now using TemplateEngine directly
from mind_swarm.services.agents.registry import AgentRegistry
from mind_swarm.services.ai_execution.ai_loop import AILoop
from mind_swarm.services.ai_execution.ai_loop_manager import AILoopManager
from mind_swarm.tools.tool_registry import get_tool_registry

logger = get_logger(__name__)

# Maximum number of wake iterations to prevent infinite loops
# This should match or exceed MAX_CONTINUATIONS in ai_loop.py
MAX_WAKE_ITERATIONS = 100


class AgentState(Enum):
    """States an agent can be in."""

    IDLE = "idle"  # Waiting for mail
    ACTIVE = "active"  # Processing
    PAUSED = "paused"  # Paused for maintenance (e.g., context management)
    RESUMING = "resuming"  # Resuming from pause
    STOPPED = "stopped"  # Terminated


@dataclass
class AgentSession:
    """Represents an agent session following agent-first principles."""

    agent_id: str
    agent_type: str
    project_id: str
    agent: Agent
    ai_loop: AILoop
    context: AgentContext
    state: AgentState = AgentState.IDLE
    background_task: asyncio.Task | None = None
    created_at: datetime = field(default_factory=datetime.now)
    last_active: datetime = field(default_factory=datetime.now)
    last_mail_check: datetime = field(default_factory=datetime.now)
    error_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    is_complete: bool = False  # Agent has completed its purpose
    completion_reason: str | None = None  # Why the agent completed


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

        # Template registry for MindSwarm pattern
        from mind_swarm.services.agents.template_registry import AgentTemplateRegistry

        self.template_registry = AgentTemplateRegistry(self.agent_registry)

        # Tool registry for agent tools
        self.tool_registry = get_tool_registry()

        # Runtime loader for hot reload support
        self.runtime_loader: Any | None = None

        # Load tools from runtime system
        self._load_runtime_tools()

        logger.info(
            f"Tool registry initialized with {self.tool_registry.get_available_tool_count()} available tools"
        )

        # AI Loop Manager - initialize with empty config dict
        # The config will come from agent definitions, not from runtime paths
        self.ai_loop_manager = AILoopManager({})

        # Mailbox
        self.mailbox = get_mailbox()

        # AGENT PATTERN: Register ourselves as the wake handler
        # ONLY the mailbox can wake agents, and it calls us to do it
        self.mailbox.set_agent_wake_handler(self._wake_agent_if_idle)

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
        instance_id: str | None = None,
        agent_id: str | None = None,
        name: str | None = None,
        aliases: set[str] | None = None,
        initial_mail: Mail | None = None,
        template_vars: dict[str, str] | None = None,
    ) -> AgentSession:
        """Create a new agent in IDLE state.

        AGENT PATTERN: Agents are ALWAYS created in IDLE state.
        NO initial prompts, NO auto-start, NO state changes.
        If you want the agent to do something, send it mail via initial_mail.

        Args:
            project_id: Project to create agent in
            agent_type: Type of agent to create
            instance_id: Optional instance ID
            agent_id: Optional agent ID (defaults to instance_id)
            name: Optional agent name
            aliases: Optional set of aliases
            initial_mail: Optional mail to send after creation

        Returns:
            AgentSession in IDLE state
        """
        # Generate agent_id if not provided
        if not agent_id:
            if instance_id:
                agent_id = instance_id
            elif agent_type:
                import uuid

                agent_id = f"{agent_type}_{uuid.uuid4().hex[:8]}"
            else:
                raise ValueError(
                    "Either agent_id, instance_id, or agent_type must be provided"
                )

        # Check if already exists
        if project_id in self.sessions and agent_id in self.sessions[project_id]:
            raise ValueError(
                f"Agent '{agent_id}' already exists in project '{project_id}'"
            )

        # Get agent configuration using template registry which handles both type and ID
        agent_info = self.template_registry.resolve_agent_info(
            agent_type=agent_type, agent_id=agent_id
        )
        if not agent_info:
            raise ValueError(
                f"No configuration found for agent type '{agent_type or agent_id}'"
            )

        # Load agent prompt with identity variables
        system_prompt = await self._load_agent_prompt(
            agent_info, template_vars or {}, agent_id=agent_id, project_id=project_id
        )

        # Create agent context with project_id
        context = AgentContext(
            agent_id=agent_id, system_prompt=system_prompt, project_id=project_id
        )

        # Store all template vars in context metadata
        # This allows agents to access any contextual information
        if template_vars:
            for key, value in template_vars.items():
                context.set_metadata(key, value)

        # Apply context management configuration from agent info
        if agent_info and agent_info.context_management:
            context.set_metadata("context_management", agent_info.context_management)
            logger.info(
                f"Applied context management config to {agent_id}: {agent_info.context_management}",
                extra={
                    "agent_id": agent_id,
                    "context_management": agent_info.context_management,
                },
            )

        # Set created_at timestamp for context policy tracking
        context.set_metadata("created_at", datetime.now(timezone.utc))

        # Create AI loop with template_vars for context
        ai_loop = self.ai_loop_manager.get_or_create_ai_loop(
            agent_id=agent_id,
            agent_config=None,
            fallback_config=dict(agent_info.ai_config) if agent_info.ai_config else {},
            project_id=project_id,
            template_vars=template_vars,
        )

        # Create agent config
        from mind_swarm.services.agents.config import AgentConfig

        generation_params: dict[str, Any] = {}
        if agent_info.ai_config:
            # AIConfig is a TypedDict, no generation_params field
            # Extract the AI config parameters if needed
            generation_params = {
                "temperature": agent_info.ai_config.get("temperature", 0.7),
            }
            # Only add max_tokens if it's specified
            if (
                "max_tokens" in agent_info.ai_config
                and agent_info.ai_config["max_tokens"] is not None
            ):
                generation_params["max_tokens"] = agent_info.ai_config["max_tokens"]

        agent_config = AgentConfig(
            description=agent_info.description,
            system_prompt=system_prompt,
            model_name=ai_loop.config.model_id,
            provider="openrouter",
            generation_params=generation_params,
            api_settings={},
        )

        # Create agent
        runtime_paths = [Path(p) for p in self.config.get("runtime_paths", [])]
        agent = Agent(
            config=agent_config,
            context=context,
            ai_loop=ai_loop,
            agent_registry_info=agent_info,
            runtime_paths=runtime_paths,
        )

        # Set mailbox service for dynamic prompt updates
        agent.set_mailbox_service(self.mailbox)

        # AGENT PATTERN: Create session in IDLE state - NO EXCEPTIONS
        session = AgentSession(
            agent_id=agent_id,
            agent_type=agent_info.agent_type,
            project_id=project_id,
            agent=agent,
            ai_loop=ai_loop,
            context=context,
            state=AgentState.IDLE,  # ALWAYS IDLE - wake via mail only
            metadata={
                "email": make_email_address(agent_id, project_id),
                "agent_type": agent_type or agent_info.agent_type,
                "template_id": agent_info.agent_type,
                "instance_id": instance_id or agent_id,
            },
        )

        # Store session
        if project_id not in self.sessions:
            self.sessions[project_id] = {}
        self.sessions[project_id][agent_id] = session

        # Register the agent's mailbox
        agent_email = make_email_address(agent_id, project_id)
        self.mailbox.register_mailbox(
            email_address=agent_email,
            agent_id=agent_id,
            project_id=project_id,
            metadata={
                "agent_type": agent_type or agent_info.agent_type,
                "template_id": agent_info.agent_type,
                "instance_id": instance_id or agent_id,
                "created_at": session.metadata.get("created_at"),
            },
        )
        logger.info(f"Registered mailbox for agent: {agent_email}")

        # Update project agent registry if project service is available
        try:
            from mind_swarm.services.project_service import ProjectService
            from mind_swarm.services.service_registry import get_service_registry

            project_service = get_service_registry().get(ProjectService)
            if project_service:
                # Determine agent category for registry
                agent_category = (
                    "project_manager"
                    if agent_type == "project_manager"
                    else (
                        "task_managers"
                        if agent_type == "task_manager"
                        else "team_members"
                    )
                )

                agent_data = {
                    "agent_id": agent_id,
                    "agent_type": agent_type or agent_info.agent_type,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "state": session.state.value,
                    "template_id": agent_info.agent_type,
                    "instance_id": instance_id or agent_id,
                }

                project_service.update_agent_registry(
                    project_id, agent_category, agent_data
                )
                logger.info(
                    f"Updated project agent registry for {agent_id} in category {agent_category}"
                )
        except Exception as e:
            logger.warning(f"Could not update project agent registry: {e}")

        # Old alias-based registry removed - using email addresses only

        # Log the system prompt for complete transparency
        narrative_logger = get_narrative_logger()
        narrative_logger.log_system_prompt(
            agent_id=agent_id, system_prompt=system_prompt, agent_name=name or agent_id
        )

        # Log model configuration
        model_name: str | None = None
        provider: str | None = None
        temperature: float | None = None
        max_tokens: int | None = None
        if agent_info.ai_config:
            # AIConfig only has 'model', not 'model_name'
            model_value = agent_info.ai_config.get("model")
            if isinstance(model_value, str):
                model_name = model_value
            provider = "openrouter"  # Default to openrouter
            temp_value = agent_info.ai_config.get("temperature")
            if isinstance(temp_value, int | float):
                temperature = float(temp_value)
            tokens_value = agent_info.ai_config.get("max_tokens")
            if isinstance(tokens_value, int):
                max_tokens = tokens_value

        # Get model capabilities from registry (enhanced with OpenRouter data)
        capabilities = None
        if model_name:
            from mind_swarm.core.model_capabilities import get_model_capabilities

            # For OpenRouter provider, the model_name already includes the provider prefix
            # so we don't need to add another one
            if provider == "openrouter":
                model_id = (
                    model_name  # model_name is already "google/gemini-2.0-flash-001"
                )
            else:
                model_id = f"{provider}/{model_name}" if provider else model_name
            capabilities = get_model_capabilities(model_id)

        # Get context size information
        context_limit = None
        current_context_size = None

        # Always try to get the model's context limit, even without context
        if model_name:
            try:
                from mind_swarm.core.model_registry import get_model_registry

                registry = get_model_registry()
                model_id = f"{provider}/{model_name}" if provider else model_name
                model_info = registry.get_model_info(model_id)
                if model_info:
                    context_limit = model_info.context_length
                    logger.debug(f"Got context limit for {model_name}: {context_limit}")
                else:
                    logger.debug(
                        f"No model info found for {model_name} from {provider}"
                    )

            except Exception as e:
                logger.debug(f"Could not get model info from registry: {e}")

        # If we have a context, get current usage
        if model_name and context:
            try:
                from mind_swarm.context.context_size_manager import (
                    get_context_size_manager,
                )
                from mind_swarm.context.unified_context import UnifiedContext

                # Check if we have a UnifiedContext (newer agents)
                if hasattr(context, "_context") and isinstance(
                    context._context, UnifiedContext
                ):
                    size_manager = get_context_size_manager()
                    size_info = size_manager.get_context_size_info(
                        context._context, model_name, provider or "openrouter"
                    )
                    # Use the context limit from size_info if we didn't get it from registry
                    if not context_limit:
                        context_limit = size_info.model_context_limit
                    current_context_size = size_info.estimated_tokens
                    # context_usage_percentage is available here: size_info.usage_percentage
                # Fallback for older AgentContext
                elif hasattr(context, "get_conversation_history"):
                    messages = context.get_conversation_history()
                    # Estimate based on message content
                    total_chars = sum(
                        len(msg.get("content", "")) + len(msg.get("role", ""))
                        for msg in messages
                    )
                    current_context_size = max(1, total_chars // 4)  # Simple estimation

                    # Calculate percentage if we have both values
                    if context_limit and current_context_size:
                        # Context usage percentage could be logged here if needed
                        pass

            except Exception as e:
                logger.debug(f"Could not get context size info for model config: {e}")

        if model_name and isinstance(model_name, str):
            narrative_logger.log_model_config(
                agent_id=agent_id,
                model_name=model_name,
                provider=provider if isinstance(provider, str) else "unknown",
                temperature=float(temperature) if temperature is not None else 0.7,
                max_tokens=max_tokens,
                capabilities=str(capabilities) if capabilities else None,
                agent_name=name or agent_id,
                context_limit=context_limit,
            )

        # AGENT PATTERN: Start background processor but agent remains IDLE
        # The processor will wait for mail to wake the agent
        task = asyncio.create_task(self._agent_processor(session))
        session.background_task = task
        self._background_tasks.add(task)
        logger.info(f"Started background processor for agent {agent_id} in IDLE state")

        logger.info(
            f"Created agent '{agent_id}' in project '{project_id}' - waiting for mail"
        )

        # Schedule initial mail to be sent asynchronously if provided
        if initial_mail:
            logger.info(f"Scheduling initial mail for agent {agent_id}")
            # Ensure proper email address
            initial_mail.to_address = make_email_address(agent_id, project_id)

            # Send initial mail in a fire-and-forget task to avoid blocking
            async def send_initial_mail_async() -> None:
                """Send initial mail after a brief delay to ensure agent is fully initialized."""
                try:
                    # Small delay to ensure agent is fully set up and ready
                    await asyncio.sleep(0.1)
                    result = self.mailbox.send_mail(initial_mail)
                    if isinstance(result, MailError):
                        logger.warning(
                            f"Failed to send initial mail to agent {agent_id}: {result.message}"
                        )
                    else:
                        logger.info(
                            f"Successfully sent initial mail to agent {agent_id}"
                        )
                except Exception as e:
                    logger.error(f"Error sending initial mail to agent {agent_id}: {e}")

            # Create task but don't await it - fire and forget
            task = asyncio.create_task(send_initial_mail_async())
            # Add to background tasks to prevent garbage collection
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)

        # Log agent creation
        try:
            # from mind_swarm.core.system_interaction_logger import log_agent_create
            # Module doesn't exist - skip logging
            pass
        except Exception as e:
            logger.debug(f"Failed to log agent creation: {e}")

        # Send notification
        await self._send_notification(
            "agent.created",
            {
                "agent_id": agent_id,
                "project_id": project_id,
                "email": make_email_address(agent_id, project_id),
                "background_processor": "running",
            },
        )

        # Agent is now fully created and registered in sessions
        # Note: Wake-on-unread-mail check is handled by the background processor
        # or by the initial mail sending task if initial_mail was provided

        return session

    async def _sync_agent_state(self, session: AgentSession) -> None:
        """Synchronize agent state to project.json.

        This method updates the agent's state in the project registry
        whenever the agent's state changes. This enables agent resurrection
        after server restarts.

        Args:
            session: The agent session to sync
        """
        try:
            from datetime import datetime, timezone

            from mind_swarm.services.project_service import ProjectService
            from mind_swarm.services.service_registry import get_service_registry

            project_service = get_service_registry().get(ProjectService)
            if not project_service:
                logger.debug(
                    f"No project service available for state sync of agent {session.agent_id}"
                )
                return

            # Determine agent category
            agent_type = session.metadata.get("agent_type", session.agent_type)
            if agent_type == "project_manager":
                agent_category = "project_manager"
            elif agent_type == "task_manager":
                agent_category = "task_managers"
            else:
                agent_category = "team_members"

            # Build agent data
            agent_data = {
                "agent_id": session.agent_id,
                "agent_type": agent_type,
                "created_at": (
                    session.created_at.isoformat()
                    if session.created_at
                    else datetime.now(timezone.utc).isoformat()
                ),
                "last_active": (
                    session.last_active.isoformat()
                    if session.last_active
                    else datetime.now(timezone.utc).isoformat()
                ),
                "state": session.state.value,
                "template_id": session.metadata.get("template_id", agent_type),
                "instance_id": session.metadata.get("instance_id", session.agent_id),
                "is_complete": session.is_complete,
                "completion_reason": session.completion_reason,
                "error_count": session.error_count,
            }

            # Add task-specific data for task managers
            if agent_category == "task_managers":
                # Look for assigned tasks in metadata or context
                assigned_tasks = []
                if hasattr(session.context, "assigned_tasks"):
                    assigned_tasks = session.context.assigned_tasks
                elif "assigned_tasks" in session.metadata:
                    assigned_tasks = session.metadata["assigned_tasks"]

                agent_data["assigned_tasks"] = assigned_tasks

            # Add team assignment data for team members
            if agent_category == "team_members":
                # Look for task assignments in metadata or context
                assigned_tasks = []
                if hasattr(session.context, "assigned_tasks"):
                    assigned_tasks = session.context.assigned_tasks
                elif "assigned_tasks" in session.metadata:
                    assigned_tasks = session.metadata["assigned_tasks"]

                agent_data["assigned_tasks"] = assigned_tasks

            # Add context metadata (e.g., task_id for task managers)
            # This ensures important context like task_id survives resurrection
            if hasattr(session.context, "_metadata") and session.context._metadata:
                # Include relevant context metadata
                for key, value in session.context._metadata.items():
                    # Skip keys that are already in agent_data or are complex objects
                    if key not in agent_data and isinstance(
                        value, str | int | float | bool | list
                    ):
                        agent_data[key] = value
                        logger.debug(
                            f"Including context metadata in persistence: {key}={value}"
                        )

            # Update the project registry
            project_service.update_agent_registry(
                session.project_id, agent_category, agent_data
            )

            logger.debug(
                f"Synced state for agent {session.agent_id} (state={session.state.value})"
            )

        except Exception as e:
            # Don't fail the operation if sync fails
            logger.warning(f"Failed to sync agent state for {session.agent_id}: {e}")

    async def _load_agent_prompt(
        self,
        agent_info: Any,
        template_vars: dict[str, str] | None = None,
        agent_id: str | None = None,
        project_id: str | None = None,
    ) -> str:
        """Load agent prompt using the template system with core identity variables."""
        # Get model name from AI config
        model_name = None
        if agent_info.ai_config:
            model_name = agent_info.ai_config.get(
                "model_name"
            ) or agent_info.ai_config.get("model")

        # Build complete template variables including core identity
        from mind_swarm.core.communication.mailbox import make_email_address

        complete_vars = {
            "agent_id": agent_id or "unknown",
            "agent_type": agent_info.agent_type,
            "project_id": project_id or "unknown",
            "agent_email": (
                make_email_address(agent_id, project_id)
                if agent_id and project_id
                else "unknown@local.mind-swarm.ai"
            ),
        }

        # Add any provided template vars
        if template_vars:
            complete_vars.update(template_vars)
            # Special handling for user_email context
            if "user_email" in template_vars:
                complete_vars[
                    "context_vars"
                ] = f"\n## Context\nUser email: {template_vars['user_email']}"

        # Ensure context_vars has a default
        if "context_vars" not in complete_vars:
            complete_vars["context_vars"] = ""

        # Load knowledge packs if specified
        knowledge_packs = []
        project_rules = None
        task_rules = None

        # Check for knowledge pack IDs in template vars
        if template_vars:
            try:
                from mind_swarm.services.knowledge_pack_service import (
                    get_knowledge_pack_service,
                )

                service = get_knowledge_pack_service()
            except Exception as e:
                logger.warning(f"Could not initialize knowledge pack service: {e}")
                service = None

            # Add project path if available
            if service and "project_path" in template_vars:
                from pathlib import Path

                service.add_project_path(Path(template_vars["project_path"]))

            # Build list of knowledge pack IDs to load
            pack_ids = []

            # First, check if agent_info has a default starter_pack
            if hasattr(agent_info, "starter_pack") and agent_info.starter_pack:
                pack_ids.append(agent_info.starter_pack)
                logger.info(f"Using agent type starter pack: {agent_info.starter_pack}")

            # Then add any additional packs specified in template_vars
            pack_ids_raw: Any = template_vars.get("knowledge_pack_ids", [])
            if isinstance(pack_ids_raw, str):
                additional_packs = [pack_ids_raw]
            else:
                additional_packs = pack_ids_raw

            # Add additional packs to the list
            pack_ids.extend(additional_packs)

            # Remove duplicates while preserving order
            seen: set[str] = set()
            unique_pack_ids = []
            for pack_id in pack_ids:
                if pack_id not in seen:
                    seen.add(pack_id)
                    unique_pack_ids.append(pack_id)
            pack_ids = unique_pack_ids

            for pack_id in pack_ids:
                try:
                    if service is not None:
                        pack = service.load_pack(pack_id)
                    else:
                        pack = None
                    if pack:
                        knowledge_packs.append(pack.to_prompt_content())
                        logger.info(
                            f"Loaded knowledge pack '{pack_id}' for agent {agent_id}"
                        )
                except Exception as e:
                    logger.warning(f"Failed to load knowledge pack '{pack_id}': {e}")

            # Load packs by tags if specified
            pack_tags_raw: Any = template_vars.get("knowledge_tags", [])
            pack_tags: list[str] = (
                [pack_tags_raw] if isinstance(pack_tags_raw, str) else pack_tags_raw
            )
            if pack_tags and service is not None:
                tagged_packs = service.get_packs_by_tags(pack_tags)
                for pack in tagged_packs:
                    if (
                        pack.to_prompt_content() not in knowledge_packs
                    ):  # Avoid duplicates
                        knowledge_packs.append(pack.to_prompt_content())
                        logger.info(
                            f"Loaded tagged pack '{pack.id}' for agent {agent_id}"
                        )

            # Load agent-type specific knowledge (unless disabled)
            if (
                agent_info.agent_type
                and not template_vars.get("skip_agent_knowledge")
                and service is not None
            ):
                # Get packs that provide capabilities for this agent type
                agent_packs = service.get_packs_by_capabilities(
                    [agent_info.agent_type, "agents"]
                )
                for pack in agent_packs:
                    pack_content = pack.to_prompt_content()
                    if pack_content not in knowledge_packs:
                        knowledge_packs.insert(0, pack_content)
                        logger.info(
                            f"Loaded agent-specific pack '{pack.id}' for agent type '{agent_info.agent_type}'"
                        )

            # Extract project/task rules if provided
            project_rules = template_vars.get("project_rules")
            task_rules = template_vars.get("task_rules")

        # Add knowledge components to template vars
        complete_vars["knowledge_packs"] = knowledge_packs
        complete_vars["project_rules"] = project_rules
        complete_vars["task_rules"] = task_rules

        # Check if agent has static_template defined
        if hasattr(agent_info, "static_template") and agent_info.static_template:
            # Use the new template-based system
            from mind_swarm.services.agents.template_engine import TemplateEngine

            # Create template engine with runtime template directories
            runtime_paths = self.config.get("runtime_paths", [])
            template_dirs = []
            for runtime_path in runtime_paths:
                # Convert string path to Path object
                runtime_path = (
                    Path(runtime_path)
                    if isinstance(runtime_path, str)
                    else runtime_path
                )
                template_dir = runtime_path / "templates"
                if template_dir.exists():
                    template_dirs.append(template_dir)

            if not template_dirs:
                raise RuntimeError(
                    f"No template directories found in runtime paths: {runtime_paths}"
                )

            template_engine = TemplateEngine(template_dirs)

            # Add tool sets to context
            complete_vars["tool_sets"] = getattr(agent_info, "tool_sets", None)
            complete_vars["model_name"] = model_name

            # Build tools array from tool_sets for template
            if (
                self.tool_registry
                and hasattr(agent_info, "tool_sets")
                and agent_info.tool_sets
            ):
                tools = []
                tool_instructions_parts = []
                all_tools = self.tool_registry.get_all_tools()

                # Filter tools based on agent's tool_sets (which map to directory names)
                for tool_name, tool in all_tools.items():
                    # Extract the tool's directory from its source path
                    source_path = tool.get("_source_path", "")
                    if source_path:
                        from pathlib import Path

                        # Get the parent directory name (e.g., "communication" from ".../tools/communication/send_mail.yaml")
                        tool_dir = Path(source_path).parent.name

                        # Check if the tool's directory matches any of the agent's tool_sets
                        if tool_dir in agent_info.tool_sets:
                            # Extract tool parameters (dict-based tools)
                            parameters = {}
                            schema = tool.get("parameters_schema", {})
                            if isinstance(schema, dict) and "properties" in schema:
                                required = schema.get("required", [])
                                for param_name, param_info in schema[
                                    "properties"
                                ].items():
                                    parameters[param_name] = {
                                        "description": param_info.get(
                                            "description", ""
                                        ),
                                        "type": param_info.get("type", "string"),
                                        "required": param_name in required,
                                        "default": param_info.get("default"),
                                    }

                            tools.append(
                                {
                                    "name": tool.get("name", "unknown"),
                                    "description": tool.get("description", ""),
                                    "parameters": parameters,
                                    "category": None,  # Categories removed
                                    "tags": tool.get("tags", []),
                                }
                            )

                            # Collect AI prompts for filtered tools
                            if "ai_prompt" in tool:
                                tool_instructions_parts.append(
                                    f"### {tool_name}\n{tool['ai_prompt']}"
                                )

                complete_vars["tools"] = tools

                # Generate tool_instructions only for the filtered tools
                if tool_instructions_parts:
                    complete_vars["tool_instructions"] = "\n\n".join(
                        tool_instructions_parts
                    )
                else:
                    complete_vars["tool_instructions"] = ""

                logger.info(
                    f"Loaded {len(tools)} tools for agent {agent_id} with tool_sets: {agent_info.tool_sets}"
                )
            else:
                complete_vars["tools"] = []
                complete_vars["tool_instructions"] = ""

            # Render the static template
            try:
                # Don't add "static/" prefix if template already starts with it
                template_name = agent_info.static_template
                if not template_name.startswith("static/"):
                    template_name = f"static/{template_name}"

                prompt = template_engine.render_static_prompt(
                    template_name=template_name,
                    context=complete_vars,
                )
                return prompt
            except Exception as e:
                logger.error(
                    f"Failed to render template {agent_info.static_template}: {e}"
                )
                raise RuntimeError(
                    f"Failed to load agent template for {agent_info.agent_type}: {e}"
                ) from e

        # If no static template, return empty prompt
        # This shouldn't happen in normal operation as all agents should have templates
        logger.warning(
            f"Agent type {agent_info.agent_type} has no static_template defined"
        )
        return ""

    async def _agent_processor(self, session: AgentSession) -> None:
        """
        Background processor for an agent following agent-first principles.

        The agent has two states:
        - IDLE: Waiting for mail (checking periodically)
        - ACTIVE: Processing (agent decides when to return to IDLE)
        """
        logger.debug(f"Starting processor for agent {session.agent_id}")

        # AGENT PATTERN: Agent starts IDLE - NO initial prompts or state changes
        # The agent will be woken by the mailbox when mail arrives
        narrative_logger = get_narrative_logger()
        narrative_logger.log_agent_awakening(
            session.agent_id, session.agent_type, "Created and waiting for mail"
        )

        try:
            while session.state != AgentState.STOPPED:
                session.last_active = datetime.now()

                if session.state == AgentState.IDLE:
                    # AGENT PATTERN: IDLE agents just sleep
                    # They will be woken by the mailbox when mail arrives
                    await asyncio.sleep(1.0)  # Small sleep to prevent tight loop
                elif session.state == AgentState.ACTIVE:
                    # AGENT PATTERN: ACTIVE agents decide what to do
                    # They can check mail, process, and return to IDLE when done
                    # This is handled by the agent itself, not the processor
                    await asyncio.sleep(0.1)  # Very small sleep to yield control
                elif session.state == AgentState.PAUSED:
                    # PAUSED agents wait until resumed
                    # They don't process mail or do any work
                    await asyncio.sleep(1.0)
                elif session.state == AgentState.RESUMING:
                    # Transition back to IDLE so mail can wake the agent
                    session.state = AgentState.IDLE
                    await self._sync_agent_state(session)
                    logger.info(f"Agent {session.agent_id} resumed to IDLE state")

                # Small delay to prevent tight loops
                await asyncio.sleep(0.1)

        except asyncio.CancelledError:
            logger.debug(f"Agent {session.agent_id} processor was cancelled")
            raise
        except Exception as e:
            logger.error(
                f"Fatal error in agent {session.agent_id} processor: {e}", exc_info=True
            )
            session.error_count += 1

            await self._send_notification(
                "agent.error",
                {
                    "agent_id": session.agent_id,
                    "project_id": session.project_id,
                    "error": str(e),
                    "error_count": session.error_count,
                },
            )
        finally:
            session.state = AgentState.STOPPED
            logger.debug(f"Processor stopped for agent {session.agent_id}")

    async def stop_agent(self, agent_identifier: str) -> None:
        """Stop an agent and clean up its resources."""
        session = self._resolve_agent_session(agent_identifier)
        if not session:
            raise ValueError(f"Agent '{agent_identifier}' not found")

        # Cancel background task
        if session.background_task:
            session.background_task.cancel()
            try:
                await session.background_task
            except asyncio.CancelledError:
                pass

        # Update state
        session.state = AgentState.STOPPED
        await self._sync_agent_state(session)

        # Remove from sessions
        project_id = session.project_id
        agent_id = session.agent_id

        # Unregister the agent's mailbox
        agent_email = session.metadata.get("email")
        if agent_email:
            if self.mailbox.unregister_mailbox(agent_email):
                logger.info(f"Unregistered mailbox for agent: {agent_email}")
            else:
                logger.warning(f"Failed to unregister mailbox for agent: {agent_email}")

        if project_id in self.sessions and agent_id in self.sessions[project_id]:
            del self.sessions[project_id][agent_id]
            if not self.sessions[project_id]:
                del self.sessions[project_id]

        # Old alias-based registry removed - using email addresses only

        logger.info(f"Stopped agent {agent_identifier}")

        await self._send_notification(
            "agent.stopped",
            {
                "agent_id": agent_id,
                "project_id": project_id,
                "email": make_email_address(agent_id, project_id),
            },
        )

    async def pause_agent(
        self, agent_id: str, project_id: str, reason: str = "Maintenance"
    ) -> bool:
        """
        Pause an agent for maintenance operations like context management.

        Args:
            agent_id: The agent's ID
            project_id: The project ID
            reason: Reason for pausing

        Returns:
            True if successfully paused, False otherwise
        """
        if project_id not in self.sessions or agent_id not in self.sessions[project_id]:
            logger.warning(
                f"Cannot pause agent {agent_id} - not found in project {project_id}"
            )
            return False

        session = self.sessions[project_id][agent_id]

        # Can only pause agents that are IDLE or ACTIVE
        if session.state not in [AgentState.IDLE, AgentState.ACTIVE]:
            logger.warning(
                f"Cannot pause agent {agent_id} in state {session.state.value}"
            )
            return False

        # Store pre-pause state and reason
        session.metadata["pause_reason"] = reason
        session.metadata["pre_pause_state"] = session.state.value
        session.metadata["paused_at"] = datetime.now(timezone.utc).isoformat()

        # Transition to PAUSED
        previous_state = session.state.value
        session.state = AgentState.PAUSED
        await self._sync_agent_state(session)

        # Log state change
        narrative_logger = get_narrative_logger()
        narrative_logger.log_agent_state_change(
            agent_id, previous_state, "PAUSED", f"Paused for: {reason}"
        )

        logger.info(f"Paused agent {agent_id} (was {previous_state}) for: {reason}")

        # Send notification
        await self._send_notification(
            "agent.paused",
            {
                "agent_id": agent_id,
                "project_id": project_id,
                "email": make_email_address(agent_id, project_id),
                "reason": reason,
                "previous_state": previous_state,
            },
        )

        return True

    async def resume_agent(self, agent_id: str, project_id: str) -> bool:
        """
        Resume a paused agent after maintenance operations.

        Args:
            agent_id: The agent's ID
            project_id: The project ID

        Returns:
            True if successfully resumed, False otherwise
        """
        if project_id not in self.sessions or agent_id not in self.sessions[project_id]:
            logger.warning(
                f"Cannot resume agent {agent_id} - not found in project {project_id}"
            )
            return False

        session = self.sessions[project_id][agent_id]

        # Can only resume PAUSED agents
        if session.state != AgentState.PAUSED:
            logger.warning(
                f"Cannot resume agent {agent_id} - not in PAUSED state (currently {session.state.value})"
            )
            return False

        # Get pause metadata
        pause_reason = session.metadata.get("pause_reason", "Unknown")
        paused_at = session.metadata.get("paused_at")

        # Clear pause metadata
        session.metadata.pop("pause_reason", None)
        session.metadata.pop("pre_pause_state", None)
        session.metadata.pop("paused_at", None)

        # Transition to RESUMING (will go to IDLE in processor)
        session.state = AgentState.RESUMING
        await self._sync_agent_state(session)

        # Calculate pause duration
        pause_duration = "unknown"
        if paused_at:
            try:
                paused_time = datetime.fromisoformat(paused_at.replace("Z", "+00:00"))
                duration = datetime.now(timezone.utc) - paused_time
                pause_duration = str(duration)
            except Exception:
                pass

        # Log state change
        narrative_logger = get_narrative_logger()
        narrative_logger.log_agent_state_change(
            agent_id, "PAUSED", "RESUMING", f"Resumed after {pause_duration}"
        )

        logger.info(f"Resumed agent {agent_id} after pause of {pause_duration}")

        # Send notification
        await self._send_notification(
            "agent.resumed",
            {
                "agent_id": agent_id,
                "project_id": project_id,
                "email": make_email_address(agent_id, project_id),
                "pause_duration": pause_duration,
                "pause_reason": pause_reason,
            },
        )

        # Send resume notification mail to the agent
        resume_mail = Mail(
            from_address="context_manager@system.local.mind-swarm.ai",
            to_address=make_email_address(agent_id, project_id),
            subject="Context Management Complete",
            body=f"Your context has been optimized during the pause. Reason for pause: {pause_reason}. You may now continue with your tasks.",
            priority=MessagePriority.NORMAL,
        )
        result = self.mailbox.send_mail(resume_mail)

        if isinstance(result, MailSuccess):
            logger.info(f"Sent resume notification to {agent_id}")
        else:
            logger.warning(
                f"Failed to send resume notification to {agent_id}: {result.message if hasattr(result, 'message') else 'Unknown error'}"
            )

        return True

    async def mark_agent_complete(self, email_address: str, reason: str) -> None:
        """Mark an agent as complete when its purpose is fulfilled.

        Args:
            email_address: Agent's email address
            reason: Why the agent is complete
        """
        session = self._resolve_agent_session(email_address)
        if not session:
            logger.warning(f"Cannot mark agent '{email_address}' complete - not found")
            return

        logger.info(f"Agent '{email_address}' marked complete: {reason}")
        session.is_complete = True
        session.completion_reason = reason

        # Sync the completion state
        await self._sync_agent_state(session)

        # Send notification
        await self._send_notification(
            "agent.complete",
            {
                "agent_id": session.agent_id,
                "project_id": session.project_id,
                "email": email_address,
                "reason": reason,
            },
        )

    async def check_context_policy(self, agent_id: str, project_id: str) -> None:
        """
        Check if an agent's context should be reset based on its policy.

        Args:
            agent_id: The agent's ID
            project_id: The project ID
        """
        if project_id not in self.sessions or agent_id not in self.sessions[project_id]:
            return

        session = self.sessions[project_id][agent_id]
        context = session.context

        # Get context management config from metadata
        context_mgmt = context.get_metadata("context_management")
        if not context_mgmt:
            return

        strategy = context_mgmt.get("strategy", "normal")
        params = context_mgmt.get("parameters", {})

        # Check based on strategy
        should_reset = False
        reason = ""

        if strategy == "entries":
            max_entries = params.get("max_entries")
            if max_entries:
                message_count = len(context.get_conversation_history())
                if message_count > max_entries:
                    should_reset = True
                    reason = f"Max entries exceeded ({message_count} > {max_entries})"

        elif strategy == "timed":
            max_age_str = params.get("max_age")
            if max_age_str:
                # Parse duration string (e.g., "2m", "1h", "7d")
                import re

                match = re.match(r"(\d+)([mhd])", max_age_str)
                if match:
                    value = int(match.group(1))
                    unit = match.group(2)

                    if unit == "m":
                        max_age = timedelta(minutes=value)
                    elif unit == "h":
                        max_age = timedelta(hours=value)
                    elif unit == "d":
                        max_age = timedelta(days=value)

                    created_at = context.get_metadata("created_at")
                    if created_at:
                        if isinstance(created_at, str):
                            created_at = datetime.fromisoformat(
                                created_at.replace("Z", "+00:00")
                            )
                        age = datetime.now(timezone.utc) - created_at
                        if age > max_age:
                            should_reset = True
                            reason = f"Max age exceeded ({age} > {max_age})"

        # Perform reset if needed
        if should_reset:
            logger.info(
                f"Resetting context for {agent_id} based on {strategy} strategy",
                extra={"agent_id": agent_id, "strategy": strategy, "reason": reason},
            )

            # Log to narrative
            narrative_logger = get_narrative_logger()
            narrative_logger.log_agent_thinking(
                agent_id,
                f"Context reset triggered: {strategy} strategy - {reason}.",
                # No additional parameters needed for log_agent_thinking
                agent_id,  # agent_id is the name
            )

            # Clear messages and update metadata
            context.clear_messages()
            context.set_metadata(
                "reset_count", context.get_metadata("reset_count", 0) + 1
            )
            context.set_metadata("last_reset", datetime.now(timezone.utc).isoformat())
            context.set_metadata("created_at", datetime.now(timezone.utc))

    async def _wake_agent_if_idle(self, email_address: str) -> None:
        """Wake an IDLE agent with the standard prompt.

        AGENT PATTERN: This is called by the mailbox when mail arrives.
        ONLY wake IDLE agents. ONLY use the standard prompt.

        Args:
            email_address: Agent's email address
        """
        session = self._resolve_agent_session(email_address)
        if not session:
            logger.warning(f"Cannot wake agent '{email_address}' - not found")
            return

        # Don't wake agents that have completed their purpose
        if session.is_complete:
            logger.info(
                f"Agent '{email_address}' is complete ({session.completion_reason}) - not waking"
            )
            return

        if session.state == AgentState.PAUSED:
            logger.info(f"Agent '{email_address}' is PAUSED - not waking until resumed")
            return

        # Check context policy before waking
        await self.check_context_policy(session.agent_id, session.project_id)

        if session.state != AgentState.IDLE:
            logger.debug(
                f"Agent '{email_address}' is not IDLE (state={session.state.value}), no wake needed"
            )
            return

        logger.info(f"Waking IDLE agent '{email_address}' - mail has arrived")

        # AGENT PATTERN: Transition to ACTIVE and give standard prompt
        session.state = AgentState.ACTIVE
        await self._sync_agent_state(session)

        narrative_logger = get_narrative_logger()
        narrative_logger.log_agent_state_change(
            session.agent_id, "IDLE", "ACTIVE", "Mail arrived - waking up"
        )
        narrative_logger.log_agent_awakening(
            session.agent_id,
            session.metadata.get("name", session.agent_id),
            "Mail has arrived in my mailbox",
        )

        # AGENT PATTERN: Check if model needs continuation markers
        model_name = None
        if session.agent.config and hasattr(session.agent.config, "model_name"):
            model_name = session.agent.config.model_name

        # Determine wake prompt based on model quirks
        uses_empty = model_name and has_quirk(model_name, "uses_empty_for_continuation")

        # AGENT PATTERN: ALWAYS use this exact prompt when waking agents
        wake_prompt = "You have mail"
        # Default to explicit marker, use empty only for models with the quirk
        continuation_prompt = (
            "" if uses_empty else "~~__ SYSTEM: CONTINUE_REQUESTED __~~"
        )

        # Continue processing while agent wants to continue
        max_iterations = MAX_WAKE_ITERATIONS
        iteration = 0

        while iteration < max_iterations:
            iteration += 1
            narrative_logger.log_agent_thinking(
                session.agent_id, f"Processing wake prompt: {wake_prompt}"
            )

            try:
                # Process the wake prompt
                result = await session.agent.process_message(wake_prompt)

                # Log agent's internal monologue
                if result:
                    # process_message always returns ProcessMessageResult (dict)
                    # Note: The API returns this as 'response' but in MindSwarm
                    # this is the agent's internal monologue/thinking, not a "response"
                    monologue = result.get("response", str(result))

                    # Extract token usage information if available
                    _token_usage = result.get("usage")

                    # Log full monologue without truncation for debugging
                    narrative_logger.log_agent_monologue(
                        session.agent_id,
                        monologue,
                        agent_name=session.metadata.get("name"),
                    )

                # Check if agent decided to stop (finish processing)
                if result and isinstance(result, dict):
                    finish_reason = result.get("finish_reason", "")
                    agent_state = result.get("agent_state", "IDLE")

                    # Only go idle if finish_reason is 'stop' AND agent didn't say CONTINUE
                    if finish_reason == "stop" and agent_state != "CONTINUE":
                        # Agent has finished processing, return to IDLE
                        session.state = AgentState.IDLE
                        await self._sync_agent_state(session)
                        narrative_logger.log_agent_state_change(
                            session.agent_id,
                            "ACTIVE",
                            "IDLE",
                            "Finished processing - waiting for mail",
                        )
                        narrative_logger.log_agent_sleeping(
                            session.agent_id,
                            "No more mail to process. I'll wait for new mail to arrive.",
                            session.metadata.get("name", session.agent_id),
                        )
                        logger.info(f"Agent '{email_address}' returned to IDLE state")

                        # Check for race condition - if mail arrived while processing, wake again
                        self._check_and_wake_agent_if_mail_exists(email_address)
                        break  # Exit the loop
                    elif agent_state == "CONTINUE":
                        # Agent wants to continue
                        logger.info(
                            f"Agent '{email_address}' wants to CONTINUE (iteration {iteration})"
                        )
                        narrative_logger.log_agent_state_change(
                            session.agent_id,
                            "ACTIVE",
                            "ACTIVE",
                            f"Continuing to process (iteration {iteration + 1})",
                        )
                        # Use continuation prompt for next iteration
                        wake_prompt = continuation_prompt
                    else:
                        # No explicit CONTINUE but finish_reason isn't 'stop'
                        logger.info(
                            f"Agent '{email_address}' staying ACTIVE (finish_reason={finish_reason})"
                        )
                        # For now, treat this as done to avoid infinite loops
                        session.state = AgentState.IDLE
                        await self._sync_agent_state(session)
                        narrative_logger.log_agent_state_change(
                            session.agent_id,
                            "ACTIVE",
                            "IDLE",
                            "No explicit state, defaulting to IDLE",
                        )
                        narrative_logger.log_agent_sleeping(
                            session.agent_id,
                            "Finished current processing. Waiting for new mail.",
                            session.metadata.get("name", session.agent_id),
                        )
                        self._check_and_wake_agent_if_mail_exists(email_address)
                        break
                else:
                    # No result or not a dict - go idle
                    session.state = AgentState.IDLE
                    await self._sync_agent_state(session)
                    narrative_logger.log_agent_state_change(
                        session.agent_id,
                        "ACTIVE",
                        "IDLE",
                        "No valid result - going idle",
                    )
                    break

            except Exception as e:
                logger.error(
                    f"Error in wake iteration {iteration} for '{email_address}': {e}"
                )
                narrative_logger.log_error(
                    session.agent_id,
                    f"Failed to process wake prompt (iteration {iteration}): {e}",
                )
                # On error, return to IDLE so agent can be woken again
                session.state = AgentState.IDLE
                await self._sync_agent_state(session)
                narrative_logger.log_agent_state_change(
                    session.agent_id,
                    "ACTIVE",
                    "IDLE",
                    "Error occurred - returning to idle",
                )
                # Check for race condition even after error
                self._check_and_wake_agent_if_mail_exists(email_address)
                break

        if iteration >= max_iterations:
            logger.error(
                f"Agent '{email_address}' exceeded maximum wake iterations ({max_iterations})"
            )
            session.state = AgentState.STOPPED
            await self._sync_agent_state(session)
            narrative_logger.log_agent_state_change(
                session.agent_id,
                "ACTIVE",
                "STOPPED",
                f"FATAL: Exceeded max iterations ({max_iterations}) - stopping agent",
            )

            # Send error notification
            await self._send_notification(
                "agent.fatal_error",
                {
                    "agent_id": session.agent_id,
                    "project_id": session.project_id,
                    "error": f"Exceeded maximum iterations ({max_iterations})",
                    "email": email_address,
                },
            )

        return

    def _check_and_wake_agent_if_mail_exists(self, email_address: str) -> None:
        """
        Check if agent has unread mail and wake them if they do.

        This helper prevents race conditions where mail arrives just as
        an agent is transitioning to IDLE state.

        Args:
            email_address: The agent's email address
        """
        mailbox = get_mailbox()
        unread_count = mailbox.get_unread_count(email_address)
        logger.info(
            f"[RACE_CHECK] Checking unread mail for '{email_address}': unread_count={unread_count}"
        )

        if mailbox.has_unread_mail(email_address):
            logger.info(
                f"[RACE_CHECK] Agent '{email_address}' has {unread_count} unread mail - waking immediately"
            )

            # Create wake task - no pending tracking needed since we check agent state in _wake_agent_if_idle
            async def wake_task() -> None:
                logger.info(f"[RACE_CHECK] Executing wake for '{email_address}'")
                await self._wake_agent_if_idle(email_address)
                logger.info(f"[RACE_CHECK] Wake completed for '{email_address}'")

            asyncio.create_task(wake_task())
        else:
            logger.info(
                f"[RACE_CHECK] No unread mail for '{email_address}' - not waking"
            )

    def get_agent_states(self) -> dict[str, dict[str, Any]]:
        """Get current state of all agents."""
        states = {}

        for project_id, agents in self.sessions.items():
            for agent_id, session in agents.items():
                email = make_email_address(agent_id, project_id)
                states[email] = {
                    "state": session.state.value,
                    "has_unread_mail": self.mailbox.has_unread_mail(email),
                    "error_count": session.error_count,
                    "last_active": session.last_active.isoformat(),
                    "created_at": session.created_at.isoformat(),
                    "agent_type": session.metadata.get("agent_type", "unknown"),
                    "project_id": project_id,
                    "agent_id": agent_id,
                    "email": email,
                }

        return states

    def _load_runtime_tools(self) -> None:
        """Load tools from the runtime system into the tool registry."""
        try:
            # The config contains runtime_paths (list of Path objects)
            runtime_paths: list[pathlib.Path] = self.config.get("runtime_paths", [])

            if not runtime_paths:
                logger.warning("No runtime paths configured for tool loading")
                return

            # Create runtime loader
            from mind_swarm.runtime.loader import RuntimeLoader

            # Store runtime loader as instance variable for hot reload
            self.runtime_loader = RuntimeLoader(runtime_paths)

            # Load tools from runtime (now returns dict[str, dict] not LoadedComponent)
            loaded_tools = self.runtime_loader.load_tools()

            # Register tool dictionaries directly (new architecture)
            for tool_name, tool_dict in loaded_tools.items():
                try:
                    # Tool dict already contains all needed data (YAML + execute_async)
                    self.tool_registry.register_tool(tool_dict)
                    logger.debug(f"Registered runtime tool: {tool_name}")
                except Exception as e:
                    logger.warning(f"Failed to register runtime tool {tool_name}: {e}")

            logger.info(f"Loaded {len(loaded_tools)} tools from runtime system")

            # Enable hot reload with custom callback to update tool registry
            if self.runtime_loader:
                from mind_swarm.runtime.hot_reload import ChangeType, ComponentChange

                def on_component_change(change: ComponentChange) -> None:
                    """Handle component changes by updating registries."""
                    # Log hot reload to narrative
                    from mind_swarm.core.logging import get_narrative_logger

                    narrative_logger = get_narrative_logger()

                    if change.component_type == "tool":
                        tool_name = change.component_id

                        if change.change_type == ChangeType.DELETED:
                            # Remove tool from registry
                            # Note: tool_registry doesn't have unregister yet
                            logger.info(
                                f"Tool deleted: {tool_name} (registry update pending)"
                            )
                            narrative_logger.log_component_reload(
                                "tool", tool_name, "deleted", "Registry update pending"
                            )
                        else:
                            # Reload the specific tool
                            logger.info(f"Reloading tool: {tool_name}")

                            # Get fresh tool data
                            if self.runtime_loader:
                                all_tools = self.runtime_loader.load_tools()
                                if tool_name in all_tools:
                                    try:
                                        # Re-register the tool (will overwrite existing)
                                        self.tool_registry.register_tool(
                                            all_tools[tool_name]
                                        )
                                        logger.info(
                                            f"Tool {tool_name} reloaded in registry"
                                        )
                                        narrative_logger.log_component_reload(
                                            "tool",
                                            tool_name,
                                            change.change_type.value,
                                            "Successfully reloaded",
                                        )
                                    except Exception as e:
                                        logger.error(
                                            f"Failed to reload tool {tool_name}: {e}"
                                        )
                                else:
                                    logger.warning(
                                        f"Tool {tool_name} not found after reload"
                                    )

                    elif change.component_type == "agent":
                        # Handle agent type changes (YAML or .j2 templates)
                        agent_type = change.component_id
                        logger.info(f"Detected agent type change: {agent_type}")

                        if change.change_type == ChangeType.DELETED:
                            logger.info(f"Agent type deleted: {agent_type}")
                            # Note: AgentRegistry doesn't support removal yet
                        else:
                            # Reload agent types
                            logger.info(f"Reloading agent type: {agent_type}")
                            try:
                                # Re-initialize the agent registry to pick up changes
                                self.agent_registry = AgentRegistry(runtime_paths)
                                logger.info(
                                    f"Agent registry reloaded with {len(self.agent_registry._agent_types)} types"
                                )

                                # Also reload template registry which depends on agent registry
                                from mind_swarm.services.agents.template_registry import (
                                    AgentTemplateRegistry,
                                )

                                self.template_registry = AgentTemplateRegistry(
                                    self.agent_registry
                                )
                                logger.info(
                                    f"Template registry reloaded for agent type: {agent_type}"
                                )
                                narrative_logger.log_component_reload(
                                    "agent",
                                    agent_type,
                                    change.change_type.value,
                                    f"Registry reloaded with {len(self.agent_registry._agent_types)} types",
                                )
                            except Exception as e:
                                logger.error(
                                    f"Failed to reload agent type {agent_type}: {e}"
                                )

                # Enable hot reload with our callback
                hot_reloader = self.runtime_loader.enable_hot_reload()
                hot_reloader.add_reload_callback(on_component_change)
                logger.info(
                    "Hot reload enabled for runtime components (tools and agent types)"
                )

        except Exception as e:
            logger.error(f"Failed to load runtime tools: {e}")

    # LEGACY METHOD - REMOVED in new tool architecture
    # Tools are now dict objects, not BaseTool instances
    def _create_tool_instance(self, loaded_component: Any) -> Any:
        """DEPRECATED: Tool creation now handled by loader directly."""
        logger.warning(
            "_create_tool_instance is deprecated - tools are now dict objects"
        )
        return None

    # LEGACY METHOD - REMOVED in new tool architecture
    # Tools are now dict objects with execute_async functions, not classes
    def _create_python_tool_instance(self, loaded_component: Any) -> Any:
        """DEPRECATED: Tool instances now created by loader directly."""
        logger.warning(
            "_create_python_tool_instance is deprecated - tools are now dict objects"
        )
        return None

    async def _send_notification(self, method: str, params: dict[str, Any]) -> None:
        """Send a notification via the callback if available."""
        logger.debug(f"Attempting to send notification: {method}")
        if self._notification_callback:
            try:
                logger.debug(f"Calling notification callback for {method}")
                await self._notification_callback(method, params)
                logger.debug(f"Successfully sent notification: {method}")
            except Exception as e:
                logger.error(f"Error sending notification {method}: {e}")
        else:
            logger.debug(f"No notification callback available for: {method}")


# Global agent manager instance
_agent_manager_instance: AgentManager | None = None


def get_agent_manager() -> AgentManager | None:
    """Get the global agent manager instance."""
    return _agent_manager_instance


def set_agent_manager(manager: AgentManager) -> None:
    """Set the global agent manager instance."""
    global _agent_manager_instance
    _agent_manager_instance = manager
