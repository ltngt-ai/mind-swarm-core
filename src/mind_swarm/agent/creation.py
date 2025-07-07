"""
Agent creation utilities and helpers.

This module contains functions for creating and configuring new agents,
including validation, context setup, and registration.
"""

import uuid
from datetime import datetime, timezone
from typing import Any

from mind_swarm.agent import Agent, AgentSession, AgentState
from mind_swarm.agent.ai_execution.ai_loop import AILoop
from mind_swarm.agent.config import AgentConfig
from mind_swarm.agent.memory.agent_context import AgentContext
from mind_swarm.communication.mailbox import make_email_address
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


def validate_agent_creation_params(
    project_id: str,
    agent_type: str | None,
    agent_id: str | None,
    instance_id: str | None,
) -> str:
    """Validate agent creation parameters and return agent_id.

    Args:
        project_id: Project to create agent in
        agent_type: Type of agent to create
        agent_id: Optional agent ID
        instance_id: Optional instance ID (for backward compatibility)

    Returns:
        agent_id: Generated or validated agent ID

    Raises:
        ValueError: If parameters are invalid or agent already exists
    """
    # Generate agent_id if not provided
    if not agent_id:
        if instance_id:
            agent_id = instance_id
        elif agent_type:
            agent_id = f"{agent_type}_{uuid.uuid4().hex[:8]}"
        else:
            raise ValueError(
                "Either agent_id, instance_id, or agent_type must be provided"
            )

    return agent_id


async def create_agent_context(
    agent_id: str,
    project_id: str,
    agent_info: Any,
    template_vars: dict[str, str] | None,
    load_agent_prompt_func: Any,
) -> AgentContext:
    """Create and configure agent context.

    Args:
        agent_id: Agent identifier
        project_id: Project identifier
        agent_info: Agent configuration info
        template_vars: Template variables
        load_agent_prompt_func: Function to load agent prompt

    Returns:
        Configured AgentContext
    """
    # Load agent prompt with identity variables
    system_prompt = await load_agent_prompt_func(
        agent_info, template_vars or {}, agent_id=agent_id, project_id=project_id
    )

    # Create agent context with project_id
    context = AgentContext(
        agent_id=agent_id, system_prompt=system_prompt, project_id=project_id
    )

    # Store all template vars in context metadata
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

    # Store agent type for training data collection
    if agent_info and hasattr(agent_info, "agent_type"):
        context.set_metadata("agent_type", agent_info.agent_type)

    # Set created_at timestamp for context policy tracking
    context.set_metadata("created_at", datetime.now(timezone.utc))

    return context


def create_minimal_agent_context(
    agent_id: str,
    project_id: str,
    agent_info: Any,
    template_vars: dict[str, str] | None,
) -> AgentContext:
    """Create minimal agent context without loading prompt.

    The agent will load its own prompt when needed.

    Args:
        agent_id: Agent identifier
        project_id: Project identifier
        agent_info: Agent configuration info
        template_vars: Template variables

    Returns:
        Minimal AgentContext
    """
    # Create agent context with empty prompt - agent will load it
    context = AgentContext(agent_id=agent_id, system_prompt="", project_id=project_id)

    # Store all template vars in context metadata
    if template_vars:
        for key, value in template_vars.items():
            context.set_metadata(key, value)

    # Apply context management configuration from agent info
    if agent_info and agent_info.context_management:
        context.set_metadata("context_management", agent_info.context_management)

    # Store agent type for training data collection
    if agent_info and hasattr(agent_info, "agent_type"):
        context.set_metadata("agent_type", agent_info.agent_type)

    # Set created_at timestamp for context policy tracking
    context.set_metadata("created_at", datetime.now(timezone.utc))

    return context


def create_agent_config(
    agent_info: Any,
    system_prompt: str,
    ai_loop: AILoop,
) -> "AgentConfig":
    """Create agent configuration.

    Args:
        agent_info: Agent template information
        system_prompt: System prompt for the agent
        ai_loop: AI loop instance

    Returns:
        AgentConfig instance
    """
    from mind_swarm.agent.config import AgentConfig

    generation_params: dict[str, Any] = {}
    if agent_info.ai_config:
        generation_params = {
            "temperature": agent_info.ai_config.get("temperature", 0.7),
        }
        # Only add max_tokens if it's specified
        if (
            "max_tokens" in agent_info.ai_config
            and agent_info.ai_config["max_tokens"] is not None
        ):
            generation_params["max_tokens"] = agent_info.ai_config["max_tokens"]

    return AgentConfig(
        description=agent_info.description,
        system_prompt=system_prompt,
        model_name=ai_loop.config.model_id,
        provider="openrouter",
        generation_params=generation_params,
        api_settings={},
    )


def create_agent_session(
    agent_id: str,
    agent_info: Any,
    project_id: str,
    agent: Agent,
    ai_loop: AILoop,
    context: AgentContext,
    instance_id: str | None,
) -> AgentSession:
    """Create an agent session.

    Args:
        agent_id: Agent identifier
        agent_info: Agent configuration info
        project_id: Project identifier
        agent: Agent instance
        ai_loop: AI loop instance
        context: Agent context
        instance_id: Optional instance ID

    Returns:
        AgentSession instance
    """
    # Extract dependency information from agent_info
    template_path = (
        agent_info.static_template if hasattr(agent_info, "static_template") else None
    )
    knowledge_packs = (
        agent_info.knowledge_packs if hasattr(agent_info, "knowledge_packs") else []
    )
    tool_sets = agent_info.tool_sets if hasattr(agent_info, "tool_sets") else []

    metadata = {
        "email": make_email_address(agent_id, project_id),
        "agent_type": agent_info.agent_type,
        "template_id": agent_info.agent_type,
        "instance_id": instance_id or agent_id,
        # Track template dependencies
        "template_path": template_path,
        "template_version": None,  # Will be set when template is loaded
        # Track knowledge pack dependencies
        "knowledge_pack_ids": knowledge_packs,
        "knowledge_versions": {},  # Will be populated as packs are loaded
        # Track tool set dependencies
        "tool_sets": tool_sets,
    }

    # Load enhancement if specified in agent_info
    enhancement = None
    logger.info(
        f"Checking for enhancement in agent_info for {agent_id}: {hasattr(agent_info, 'enhancement')}"
    )
    if hasattr(agent_info, "enhancement"):
        logger.info(
            f"Enhancement field value: {getattr(agent_info, 'enhancement', None)}"
        )
    if hasattr(agent_info, "enhancement") and agent_info.enhancement:
        try:
            # Parse the enhancement path (e.g., "agent_enhancements.ui.UiEnhancement")
            parts = agent_info.enhancement.split(".")
            module_path = ".".join(parts[:-1])
            class_name = parts[-1]

            # Import the module
            import importlib

            module = importlib.import_module(module_path)
            enhancement_class = getattr(module, class_name)

            # Create enhancement instance
            enhancement = enhancement_class(agent_info.agent_type)
            logger.info(
                f"Loaded enhancement {agent_info.enhancement} for agent {agent_id}"
            )
        except Exception as e:
            logger.warning(f"Failed to load enhancement {agent_info.enhancement}: {e}")

    return AgentSession(
        agent_id=agent_id,
        agent_type=agent_info.agent_type,
        project_id=project_id,
        agent=agent,
        ai_loop=ai_loop,
        context=context,
        state=AgentState.IDLE,  # ALWAYS IDLE - wake via mail only
        metadata=metadata,
        enhancement=enhancement,
    )


async def register_agent_in_systems(
    session: AgentSession,
    agent_info: Any,
    name: str | None,
    mailbox: Any,
    update_project_registry_func: Any,
    log_model_config_func: Any,
) -> None:
    """Register agent in various systems (mailbox, project registry, etc).

    Args:
        session: Agent session to register
        agent_info: Agent configuration info
        name: Optional agent name
        mailbox: Mailbox service
        update_project_registry_func: Function to update project registry
        log_model_config_func: Function to log model configuration
    """
    # Register the agent's mailbox
    agent_email = make_email_address(session.agent_id, session.project_id)
    mailbox.register_mailbox(
        email_address=agent_email,
        agent_id=session.agent_id,
        project_id=session.project_id,
        metadata={
            "agent_type": session.metadata.get("agent_type", agent_info.agent_type),
            "template_id": agent_info.agent_type,
            "created_at": session.metadata.get("created_at"),
        },
    )
    logger.info(f"Registered mailbox for agent: {agent_email}")

    # Update project agent registry if project service is available
    await update_project_registry_func(session, agent_info)

    # Agent will log its own system prompt
    if hasattr(session.agent, "_narrative_logger") and session.agent._narrative_logger:
        system_prompt = session.context.get_system_prompt()
        if system_prompt:
            session.agent._narrative_logger.log_system_prompt(
                agent_id=session.agent_id,
                system_prompt=system_prompt,
            )

    # Log model configuration
    await log_model_config_func(session, agent_info, name)
