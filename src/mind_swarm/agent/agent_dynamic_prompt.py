"""
Tag-based dynamic prompt generation for agents.

This uses tags from agent type definitions to select appropriate
dynamic prompt templates, avoiding hard-coded agent type mappings.
"""

from typing import Any

from mind_swarm.agent.dynamic_prompt_provider import TagBasedDynamicPromptProvider
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


async def generate_dynamic_prompt(agent: Any) -> str | None:
    """
    Generate dynamic prompt using the tag-based template system.

    This replacement for Agent._generate_dynamic_prompt:
    - Uses tags from agent type definition to select templates
    - No hard-coded agent type mappings
    - Extensible without core code changes
    - Fails gracefully with sensible defaults

    Args:
        agent: The Agent instance

    Returns:
        Rendered dynamic prompt or None if not configured
    """
    # Check if template engine was initialized
    if not agent.template_engine:
        logger.info("Template engine not initialized, skipping dynamic prompt")
        return None

    # Check if agent has registry info
    if not hasattr(agent, "agent_registry_info") or not agent.agent_registry_info:
        logger.info(f"No registry info for agent {agent.agent_id}")
        return None

    # Get agent type and tags
    agent_type = getattr(agent.agent_registry_info, "agent_type", None)
    if not agent_type:
        logger.info(f"No agent type for agent {agent.agent_id}")
        return None

    # Get tags from agent registry info
    agent_tags = getattr(agent.agent_registry_info, "tags", []) or []

    # Also check for dynamic_prompt_tags field specifically for dynamic prompts
    dynamic_tags = getattr(agent.agent_registry_info, "dynamic_prompt_tags", []) or []

    # Log what we found
    logger.info(f"Agent {agent.agent_id} registry info: {agent.agent_registry_info}")
    logger.info(
        f"Agent {agent.agent_id} tags: {agent_tags}, dynamic_prompt_tags: {dynamic_tags}"
    )

    # Combine both tag sources, with dynamic_prompt_tags taking precedence
    all_tags = dynamic_tags + agent_tags

    # If no tags at all, return None (agent opts out of dynamic prompts)
    if not all_tags:
        logger.info(f"No tags configured for agent {agent.agent_id}, no dynamic prompt")
        return None

    logger.info(f"Agent {agent.agent_id} has tags: {all_tags}")

    try:
        # Create provider instance
        provider = TagBasedDynamicPromptProvider()

        # Get agent email from static context
        agent_email = None
        if agent.prompt_context and agent.prompt_context.static_context:
            agent_email = agent.prompt_context.static_context.get("agent_email")

        # Get project ID from context
        project_id = None
        if hasattr(agent.context, "project_id"):
            project_id = agent.context.project_id

        # Get context metadata
        context_metadata = {}
        if hasattr(agent.context, "get_metadata"):
            # Get all metadata at once
            context_metadata = {
                "user_email": agent.context.get_metadata("user_email"),
                "task_id": agent.context.get_metadata("task_id"),
                "task_manager_id": agent.context.get_metadata("task_manager_id"),
                "session_start": agent.context.get_metadata("session_start"),
            }

        # Get context usage if available
        context_usage = None
        try:
            # IMPORTANT: Don't call retrieve_messages() here as it would cause infinite recursion!
            # Instead, access the stored messages directly
            messages = []
            if hasattr(agent.context, "_messages"):
                messages = agent.context._messages

            # Also need to include the system prompt in token calculation
            system_prompt = (
                agent.context.get_system_prompt()
                if hasattr(agent.context, "get_system_prompt")
                else None
            )

            # Get model info for context limit
            model_name = (
                agent.config.model_name
                if hasattr(agent, "config") and hasattr(agent.config, "model_name")
                else None
            )

            if model_name and messages:
                # Calculate total tokens from all messages

                # Estimate tokens for all messages AND system prompt
                total_chars = 0

                # Add system prompt characters
                if system_prompt:
                    total_chars += len(system_prompt)

                # Add all message characters
                for msg in messages:
                    content = msg.get("content", "")
                    if content:
                        total_chars += len(content)
                    # Add some overhead for role and structure
                    total_chars += 20

                # Use the simple heuristic: ~4 characters per token
                # Add 10% buffer for formatting and special tokens
                estimated_tokens = int((total_chars / 4) * 1.1)

                # Get model context limit
                model_context_limit = None
                try:
                    from mind_swarm.ai_models.model_registry import get_model_registry

                    model_registry = get_model_registry()
                    model_info = model_registry.get_model_info(model_name)
                    if model_info and hasattr(model_info, "context_length"):
                        model_context_limit = int(model_info.context_length)
                except Exception as e:
                    logger.debug(f"Could not get model context limit: {e}")

                if not model_context_limit:
                    # Default context limits for common models
                    if "gpt-4" in model_name:
                        model_context_limit = 128000
                    elif "gpt-3.5" in model_name:
                        model_context_limit = 16385
                    elif "claude" in model_name:
                        model_context_limit = 200000
                    elif "gemini" in model_name:
                        model_context_limit = 1048576
                    else:
                        model_context_limit = 100000

                context_usage = {
                    "tokens_used": estimated_tokens,
                    "max_tokens": model_context_limit,
                    "message_count": len(messages),
                }
                logger.info(f"Got context usage for {agent.agent_id}: {context_usage}")
            else:
                logger.info(
                    f"No model_name available or no messages for agent {agent.agent_id}"
                )
        except Exception as e:
            logger.info(f"Failed to get context usage: {e}")

        # Gather all dynamic data based on tags
        template_name, context_data = await provider.gather_dynamic_data(
            agent_id=agent.agent_id,
            agent_type=agent_type,
            agent_tags=all_tags,
            agent_email=agent_email,
            project_id=project_id,
            context_metadata=context_metadata,
            context_usage=context_usage,
        )

        # Log which template was selected
        logger.info(
            f"Selected template {template_name} for agent {agent_type} "
            f"with tags {all_tags}"
        )

        # Render the template
        logger.info(
            f"Rendering template {template_name} with context keys: {list(context_data.keys())}"
        )
        dynamic_prompt = agent.template_engine.render_static_prompt(
            template_name=template_name, context=context_data
        )
        logger.info(
            f"Template rendered, result: {dynamic_prompt[:100] if dynamic_prompt else 'None'}"
        )

        # Log to narrative logger if available
        if hasattr(agent, "_narrative_logger") and agent._narrative_logger:
            try:
                # Get the correct agent ID for logging
                agent_id_for_logging = (
                    agent.context.agent_id
                    if hasattr(agent.context, "agent_id") and agent.context.agent_id
                    else agent.agent_id
                )

                # Update status
                agent._narrative_logger.update_agent_status(
                    agent_id=agent_id_for_logging,
                    unread_messages=context_data.get("unread_count", 0),
                )

                # Log the dynamic prompt
                if dynamic_prompt:
                    agent._narrative_logger.log_agent_prompt(
                        agent_id=agent_id_for_logging,
                        prompt=f"[DYNAMIC STATUS]\n{dynamic_prompt}",
                    )
            except Exception as e:
                logger.info(f"Failed to log to narrative logger: {e}")

        logger.info(
            f"Returning dynamic prompt for {agent.agent_id}: {dynamic_prompt[:100] if dynamic_prompt else 'None'}"
        )
        return str(dynamic_prompt) if dynamic_prompt else None

    except Exception as e:
        logger.error(f"Error generating dynamic prompt: {e}")
        # Return None on error - let the system fall back to static prompt only
        return None
