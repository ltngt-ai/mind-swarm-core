"""
AI Loop Manager for managing per-agent AI loop instances.

This manager maintains a registry of AI loops for each agent,
enabling different AI models and configurations per agent.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Optional

from mind_swarm.agent.ai_execution.ai_config import AIExecutionConfig
from mind_swarm.agent.ai_execution.ai_loop import AILoop
from mind_swarm.agent.ai_execution.ai_loop_factory import AILoopFactory
from mind_swarm.core.logging import get_logger

if TYPE_CHECKING:
    from mind_swarm.agent.config import AgentConfig

logger = get_logger(__name__)


@dataclass
class AILoopEntry:
    """Entry for tracking an AI loop instance."""

    agent_id: str
    ai_loop: AILoop
    config: AIExecutionConfig


class AILoopManager:
    """
    Manages AI loop instances for agents.

    This manager ensures each agent has its own AI loop instance
    with potentially different AI models and configurations.
    """

    def __init__(self, default_config: dict[str, Any] | None = None):
        """
        Initialize the AI Loop Manager.

        Args:
            default_config: Default configuration for AI loops when agent
                          doesn't specify custom settings
        """
        self._ai_loops: dict[str, AILoopEntry] = {}
        self._default_config = default_config or {}
        logger.info("AILoopManager initialized")

    def get_or_create_ai_loop(
        self,
        agent_id: str,
        project_id: str,
        agent_config: Optional["AgentConfig"] = None,
        fallback_config: dict[str, Any] | None = None,
        template_vars: dict[str, str] | None = None,
    ) -> AILoop:
        """
        Get existing AI loop for agent or create a new one.

        Args:
            agent_id: Unique identifier for the agent
            project_id: Project identifier (required for overrides and context)
            agent_config: Optional agent configuration with AI settings
            fallback_config: Fallback configuration if agent config missing
            template_vars: Optional template variables for context

        Returns:
            AILoop instance for the agent
        """
        # Check if we already have an AI loop for this agent
        if agent_id in self._ai_loops:
            logger.debug(f"Returning existing AI loop for agent {agent_id}")
            return self._ai_loops[agent_id].ai_loop

        # Create new AI loop
        logger.info(f"Creating new AI loop for agent {agent_id}")

        # Determine configuration
        if agent_config:
            # Use agent-specific configuration - get API key from fallback_config or default
            api_key = ""
            if fallback_config and "api_key" in fallback_config:
                api_key = fallback_config["api_key"]
            elif "api_key" in self._default_config:
                api_key = self._default_config["api_key"]
            else:
                # Try to get from agent config's api_settings
                api_key = agent_config.api_settings.get("api_key", "")

            loop_config = AIExecutionConfig.from_agent_config(agent_config, api_key)
            logger.info(
                f"Using agent-specific config: model={loop_config.model_id}, "
                f"provider={loop_config.provider}"
            )
        else:
            # Use fallback or default configuration
            config_dict = fallback_config or self._default_config
            logger.debug(f"Config dict for agent {agent_id}: {config_dict}")
            loop_config = self._create_config_from_dict(config_dict)
            logger.info(
                f"Using default config for {agent_id}: model={loop_config.model_id}, "
                f"provider={loop_config.provider}, has_api_key={bool(loop_config.api_key)}"
            )

        # Create agent context with project_id
        agent_context: dict[str, Any] = {
            "agent_id": agent_id,
            "agent_name": agent_id,  # Use agent_id as name since we removed name field
            "project_id": project_id,
        }

        # Add RFC 2822 email address
        if project_id:
            from mind_swarm.communication.mailbox import make_email_address

            agent_context["agent_email"] = make_email_address(agent_id, project_id)

        # Add template_vars if provided (for UI agents with user_email, etc.)
        if template_vars:
            agent_context["template_vars"] = template_vars
            # Check if use_dspy_loop is in template_vars
            if "use_dspy_loop" in template_vars:
                agent_context["use_dspy_loop"] = template_vars["use_dspy_loop"]
                logger.info(
                    f"Found use_dspy_loop in template_vars: {template_vars['use_dspy_loop']}"
                )
            # Add agent_type if provided
            if "agent_type" in template_vars:
                agent_context["agent_type"] = template_vars["agent_type"]
                logger.info(
                    f"Found agent_type in template_vars: {template_vars['agent_type']}"
                )

        # Add use_dspy_loop flag if specified in agent config
        if agent_config and hasattr(agent_config, "use_dspy_loop"):
            agent_context["use_dspy_loop"] = agent_config.use_dspy_loop

        # Create AI loop with required IDs
        logger.info(f"Passing agent_context to factory: {agent_context}")
        ai_loop = AILoopFactory.create_ai_loop(
            loop_config, project_id, agent_id, agent_context
        )

        # Store in registry
        self._ai_loops[agent_id] = AILoopEntry(
            agent_id=agent_id, ai_loop=ai_loop, config=loop_config
        )

        return ai_loop

    def _create_config_from_dict(
        self, config_dict: dict[str, Any]
    ) -> AIExecutionConfig:
        """Create AIExecutionConfig from a configuration dictionary."""
        import os  # Import at function level to ensure it's available in all branches

        logger.debug(
            f"_create_config_from_dict called with keys: {list(config_dict.keys())}"
        )

        # Handle two config formats:
        # 1. Agent ai_config format: {model: ..., provider: ..., generation_params: {...}}
        # 2. Main config format: {openrouter: {model: ..., params: {...}}}

        if "model" in config_dict:
            # Agent ai_config format (provider is optional, defaults to openrouter)
            generation_params = config_dict.get("generation_params", {})

            # Temperature can be at top level or in generation_params
            temperature = config_dict.get(
                "temperature", generation_params.get("temperature", 0.7)
            )

            # Get API key from various sources
            api_key = config_dict.get("api_key")
            if not api_key:
                # Try environment variable
                api_key = os.environ.get("OPENROUTER_API_KEY")
                if api_key:
                    logger.info(
                        "Using API key from OPENROUTER_API_KEY environment variable"
                    )
            if not api_key:
                # Try main config openrouter section
                api_key = self._default_config.get("openrouter", {}).get("api_key")
                if api_key:
                    logger.info("Using API key from default config")

            if not api_key:
                logger.warning(
                    "No API key found in config_dict, environment, or default config"
                )

            # Log the model being used from agent config
            logger.info(f"Using model from agent ai_config: {config_dict['model']}")

            return AIExecutionConfig(
                model_id=config_dict["model"],
                provider=config_dict.get(
                    "provider", "openrouter"
                ),  # Default to openrouter if not specified
                temperature=temperature,
                max_tokens=generation_params.get("max_tokens", 4000),
                max_reasoning_tokens=generation_params.get("max_reasoning_tokens"),
                api_key=api_key or "",
                reasoning_strategy=generation_params.get("reasoning_strategy", "auto"),
                store_reasoning=generation_params.get("store_reasoning", True),
                reasoning_format=generation_params.get("reasoning_format", "text"),
                provider_settings=generation_params,
            )
        else:
            # Main config format
            openrouter_config = config_dict.get("openrouter", {})
            params = openrouter_config.get("params", {})

            # Get API key from various sources for main config format too
            api_key = openrouter_config.get("api_key")
            if not api_key:
                api_key = os.environ.get("OPENROUTER_API_KEY")
                if api_key:
                    logger.info(
                        "Using API key from OPENROUTER_API_KEY environment variable"
                    )
                else:
                    logger.warning(
                        f"OPENROUTER_API_KEY env var is: {repr(os.environ.get('OPENROUTER_API_KEY'))}"
                    )

            if not api_key:
                logger.warning(
                    f"No API key found. Config api_key: {repr(openrouter_config.get('api_key'))}, env: {repr(os.environ.get('OPENROUTER_API_KEY'))}"
                )

            return AIExecutionConfig(
                model_id=openrouter_config.get("model", "openai/gpt-3.5-turbo"),
                provider="openrouter",  # Default for now
                temperature=params.get("temperature", 0.7),
                max_tokens=params.get("max_tokens", 4000),
                max_reasoning_tokens=params.get("max_reasoning_tokens"),
                api_key=api_key or "",
                reasoning_strategy=params.get("reasoning_strategy", "auto"),
                store_reasoning=params.get("store_reasoning", True),
                reasoning_format=params.get("reasoning_format", "text"),
                provider_settings=params,
            )

    def remove_ai_loop(self, agent_id: str) -> bool:
        """
        Remove an AI loop from the manager.

        Args:
            agent_id: Agent identifier

        Returns:
            True if removed, False if not found
        """
        if agent_id in self._ai_loops:
            del self._ai_loops[agent_id]
            logger.info(f"Removed AI loop for agent {agent_id}")
            return True
        return False

    def get_ai_loop(self, agent_id: str) -> AILoop | None:
        """
        Get AI loop for an agent without creating.

        Args:
            agent_id: Agent identifier

        Returns:
            AI loop instance or None if not found
        """
        entry = self._ai_loops.get(agent_id)
        return entry.ai_loop if entry else None

    def get_active_models(self) -> dict[str, str]:
        """
        Get a summary of active models by agent.

        Returns:
            Dictionary mapping agent_id to model name
        """
        return {
            agent_id: entry.config.model_id
            for agent_id, entry in self._ai_loops.items()
        }

    def cleanup(self) -> None:
        """Clean up all AI loops."""
        for agent_id in list(self._ai_loops.keys()):
            self.remove_ai_loop(agent_id)
        logger.info("AILoopManager cleaned up")
