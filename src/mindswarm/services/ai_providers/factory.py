"""AI Provider Factory for creating service instances"""

import threading

from mindswarm.core.exceptions import ConfigError
from mindswarm.core.logging import get_logger
from mindswarm.services.ai_execution.ai_config import AIConfig
from mindswarm.services.ai_execution.ai_config_validated import ValidatedAIConfig
from mindswarm.services.ai_providers.base import AIService

logger = get_logger(__name__)


class AIProviderFactory:
    """
    Factory for creating AI service provider instances.
    Supports multiple providers with a unified interface.
    """

    # Registry of available providers
    _providers: dict[str, type[AIService]] = {
        # Providers are registered at runtime to avoid circular imports
    }

    @classmethod
    def register_provider(cls, name: str, provider_class: type[AIService]) -> None:
        """
        Register a new AI provider.

        Args:
            name: Provider identifier (e.g., "openrouter", "anthropic")
            provider_class: Class implementing AIService interface
        """
        if not issubclass(provider_class, AIService):
            raise TypeError("Provider class must implement AIService interface")

        cls._providers[name.lower()] = provider_class
        logger.info(f"Registered AI provider: {name}")

    @classmethod
    def create_provider(
        cls,
        provider_name: str,
        config: AIConfig | ValidatedAIConfig | dict,
        shutdown_event: threading.Event | None = None,
    ) -> AIService:
        """
        Create an AI service provider instance.

        Args:
            provider_name: Name of the provider to create
            config: AI configuration (AIConfig, ValidatedAIConfig, or dict)
            shutdown_event: Optional shutdown event for graceful termination

        Returns:
            AIService instance

        Raises:
            ConfigError: If provider is not found or configuration is invalid
        """
        # Import here to avoid circular imports
        from mindswarm.services.ai_execution.ai_config_validated import (
            ValidatedAIConfig,
        )

        # Validate and convert config if needed
        if isinstance(config, dict):
            try:
                config = ValidatedAIConfig.from_dict(config)
            except Exception as e:
                logger.error(
                    f"Error converting config dictionary to ValidatedAIConfig: {e}"
                )
                raise ConfigError(f"Invalid configuration provided: {e}") from e
        elif not isinstance(config, AIConfig | ValidatedAIConfig):
            raise ConfigError(f"Invalid config type: {type(config)}")

        provider_key = provider_name.lower()

        if provider_key not in cls._providers:
            available = ", ".join(cls._providers.keys())
            raise ConfigError(
                f"Unknown AI provider: '{provider_name}'. "
                f"Available providers: {available}"
            )

        provider_class = cls._providers[provider_key]

        try:
            # Create provider instance
            # Note: concrete provider classes have their own constructors
            provider = provider_class(config=config, shutdown_event=shutdown_event)  # type: ignore[call-arg]
            logger.info(
                f"Created {provider_name} AI provider for model: {config.model_id}"
            )
            return provider

        except Exception as e:
            logger.error(f"Failed to create {provider_name} provider: {e}")
            raise ConfigError(
                f"Failed to initialize {provider_name} provider: {e}"
            ) from e

    @classmethod
    def list_providers(cls) -> list[str]:
        """
        Get list of available provider names.

        Returns:
            List of registered provider names
        """
        return list(cls._providers.keys())

    @classmethod
    def is_provider_available(cls, provider_name: str) -> bool:
        """
        Check if a provider is available.

        Args:
            provider_name: Name of the provider to check

        Returns:
            True if provider is registered
        """
        return provider_name.lower() in cls._providers
