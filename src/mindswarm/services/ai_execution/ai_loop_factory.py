"""
AI Loop Factory for creating configured AI loop instances.

This factory enables creation of AI loops with different configurations,
supporting the per-agent AI loop architecture.
"""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from mindswarm.core.logging import get_logger
from mindswarm.services.ai_execution.ai_config import AIConfig
from mindswarm.services.ai_execution.ai_loop import AILoop

if TYPE_CHECKING:
    from mindswarm.services.agents.config import AgentConfig

logger = get_logger(__name__)


@dataclass
class AILoopConfig:
    """Configuration for creating an AI loop instance."""

    model: str = "openai/gpt-3.5-turbo"
    provider: str = "openrouter"
    temperature: float = 0.7
    max_tokens: int = 4000
    max_reasoning_tokens: int | None = None
    api_key: str | None = None
    api_settings: dict[str, Any] = field(default_factory=dict)
    generation_params: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_agent_config(cls, agent_config: "AgentConfig") -> "AILoopConfig":
        """Create AILoopConfig from an AgentConfig."""
        # Merge generation params with explicit settings
        generation_params = agent_config.generation_params.copy()

        return cls(
            model=agent_config.model_name,
            provider=agent_config.provider,
            temperature=generation_params.get("temperature", 0.7),
            max_tokens=generation_params.get("max_tokens", 4000),
            max_reasoning_tokens=generation_params.get("max_reasoning_tokens"),
            api_key=agent_config.api_settings.get("api_key"),
            api_settings=agent_config.api_settings,
            generation_params=generation_params,
        )


class AILoopFactory:
    """Factory for creating AI loop instances with different configurations."""

    @classmethod
    def create_ai_loop(
        cls, config: AILoopConfig, agent_context: dict[str, Any] | None = None
    ) -> AILoop:
        """
        Create a configured AI loop instance.

        Args:
            config: AI loop configuration
            agent_context: Optional agent context information

        Returns:
            Configured AILoop instance

        Raises:
            ValueError: If provider is not supported
        """
        # Create AI config
        ai_config = AIConfig(
            provider=config.provider,
            api_key=config.api_key or "",  # AIService will handle missing API key
            model_id=config.model,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
            max_reasoning_tokens=config.max_reasoning_tokens,
            provider_settings=config.api_settings,
        )

        # Create override-aware AI service
        from mindswarm.services.ai_execution.override_integration import (
            create_override_aware_service,
        )

        # Extract project_id and agent_id from context if available
        project_id = None
        agent_id = None
        if agent_context:
            project_id = agent_context.get("project_id")
            agent_id = agent_context.get("agent_id")

        # Create service with override support
        ai_service = create_override_aware_service(
            config=ai_config, project_id=project_id, agent_id=agent_id
        )

        # Register provider instance with model registry for dynamic capability discovery
        try:
            from mindswarm.model_registry import get_model_registry  # type: ignore[import-not-found]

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

        # Create and return AI loop
        # OverrideAwareAIService implements the AIService interface
        ai_loop = AILoop(
            config=ai_config, ai_service=ai_service, agent_context=agent_context  # type: ignore[arg-type]
        )

        logger.info(
            f"Created AI loop with model={config.model}, "
            f"provider={config.provider}, temperature={config.temperature}"
        )

        return ai_loop

    @classmethod
    def register_provider(cls, name: str, provider_class: type) -> None:
        """Register a new AI service provider."""
        from mindswarm.services.ai_providers import AIProviderFactory

        AIProviderFactory.register_provider(name, provider_class)
        logger.info(f"Registered AI provider via factory: {name}")
