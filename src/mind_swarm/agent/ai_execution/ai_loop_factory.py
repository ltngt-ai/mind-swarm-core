"""
AI Loop Factory for creating configured AI loop instances.

This factory enables creation of AI loops with different configurations,
supporting the per-agent AI loop architecture.
"""

from typing import TYPE_CHECKING, Any

from mind_swarm.agent.ai_execution.ai_config import AgentContext, AIExecutionConfig
from mind_swarm.agent.ai_execution.ai_loop import AILoop
from mind_swarm.core.logging import get_logger

if TYPE_CHECKING:
    from mind_swarm.agent.config import AgentConfig

logger = get_logger(__name__)


# AILoopConfig is now AIExecutionConfig - this is the shared configuration
# No need for a separate AILoopConfig class


class AILoopFactory:
    """Factory for creating AI loop instances with different configurations."""

    @classmethod
    def create_ai_loop(
        cls,
        config: AIExecutionConfig,
        project_id: str,
        agent_id: str,
        additional_context: dict[str, Any] | None = None,
    ) -> AILoop:
        """
        Create a configured AI loop instance.

        Args:
            config: AI execution configuration
            project_id: Project identifier (required for overrides)
            agent_id: Agent identifier (required for overrides)
            additional_context: Optional additional context (user_email, task_id, etc.)

        Returns:
            Configured AILoop instance

        Raises:
            ValueError: If provider is not supported
        """
        # Apply any configuration overrides first
        from mind_swarm.core.config.overrides import get_override_manager

        # Convert config to dict, apply overrides, then back to config
        config_dict = {
            "provider": config.provider,
            "api_key": config.api_key,
            "model_id": config.model_id,
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
            "max_reasoning_tokens": config.max_reasoning_tokens,
            "reasoning_strategy": config.reasoning_strategy,
            "store_reasoning": config.store_reasoning,
            "reasoning_format": config.reasoning_format,
            "provider_settings": config.provider_settings,
        }

        # Apply any project/agent-specific overrides
        override_manager = get_override_manager()
        effective_config_dict = override_manager.apply_overrides(
            config_dict, project_id=project_id, agent_id=agent_id
        )

        # Create new config with overrides applied
        effective_config = AIExecutionConfig(
            model_id=effective_config_dict["model_id"],
            provider=effective_config_dict["provider"],
            api_key=effective_config_dict["api_key"],
            temperature=effective_config_dict.get("temperature", config.temperature),
            max_tokens=effective_config_dict.get("max_tokens", config.max_tokens),
            max_reasoning_tokens=effective_config_dict.get(
                "max_reasoning_tokens", config.max_reasoning_tokens
            ),
            reasoning_strategy=effective_config_dict.get(
                "reasoning_strategy", config.reasoning_strategy
            ),
            store_reasoning=effective_config_dict.get(
                "store_reasoning", config.store_reasoning
            ),
            reasoning_format=effective_config_dict.get(
                "reasoning_format", config.reasoning_format
            ),
            provider_settings=effective_config_dict.get(
                "provider_settings", config.provider_settings
            ),
        )

        # Create AI service directly with the clean config
        from mind_swarm.services.ai_providers.factory import AIProviderFactory

        ai_service = AIProviderFactory.create_provider(
            provider_name=effective_config.provider, config=effective_config
        )

        # Register provider instance with model registry for dynamic capability discovery
        try:
            from mind_swarm.ai_models.model_registry import get_model_registry

            model_registry = get_model_registry()

            # Only register if provider supports list_models
            if hasattr(ai_service, "list_models"):
                model_registry.register_provider(config.provider, ai_service)
                logger.debug(
                    f"Registered {config.provider} provider with model registry"
                )
            else:
                logger.debug(
                    f"Provider {config.provider} doesn't support list_models, skipping model registry registration"
                )
        except Exception as e:
            logger.debug(f"Could not register provider with model registry: {e}")

        # Create required agent context
        agent_context: AgentContext = {
            "project_id": project_id,
            "agent_id": agent_id,
        }

        # Add optional context if provided
        if additional_context:
            agent_context.update(additional_context)  # type: ignore

        # Create and return AI loop
        # Convert AgentContext to dict if needed
        context_dict = dict(agent_context)

        # Check if we should use DSPy AI loop
        use_dspy = (
            additional_context and additional_context.get("use_dspy_loop") == "true"
        )
        logger.info(f"AILoopFactory - additional_context: {additional_context}")
        logger.info(f"AILoopFactory - use_dspy: {use_dspy}")

        if use_dspy:
            # Create DSPy AI loop
            from mind_swarm.agent.ai_execution.dspy_loop import DSPyAILoop

            ai_loop: AILoop = DSPyAILoop(
                config=effective_config,
                ai_service=ai_service,
                agent_context=context_dict,
            )
            logger.info(
                f"Created DSPy AI loop with model={effective_config.model_id}, "
                f"provider={effective_config.provider}"
            )
        else:
            # Create regular AI loop
            ai_loop = AILoop(
                config=effective_config,
                ai_service=ai_service,
                agent_context=context_dict,
            )
            logger.info(
                f"Created AI loop with model={effective_config.model_id}, "
                f"provider={effective_config.provider}, temperature={effective_config.temperature}"
            )

        return ai_loop

    @classmethod
    def create_from_agent_config(
        cls,
        agent_config: "AgentConfig",
        api_key: str,
        project_id: str,
        agent_id: str,
        additional_context: dict[str, Any] | None = None,
    ) -> AILoop:
        """
        Create AI loop from AgentConfig.

        Args:
            agent_config: Agent configuration
            api_key: API key for the provider
            project_id: Project identifier (required for overrides)
            agent_id: Agent identifier (required for overrides)
            additional_context: Optional additional context (user_email, task_id, etc.)

        Returns:
            Configured AILoop instance
        """
        # Convert AgentConfig to AIExecutionConfig
        execution_config = AIExecutionConfig.from_agent_config(agent_config, api_key)

        # Create AI loop using the execution config
        return cls.create_ai_loop(
            execution_config, project_id, agent_id, additional_context
        )

    @classmethod
    def register_provider(cls, name: str, provider_class: type) -> None:
        """Register a new AI service provider."""
        from mind_swarm.services.ai_providers import AIProviderFactory

        AIProviderFactory.register_provider(name, provider_class)
        logger.info(f"Registered AI provider via factory: {name}")
