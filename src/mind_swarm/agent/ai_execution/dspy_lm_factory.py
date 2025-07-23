"""Centralized DSPy Language Model factory for Mind-Swarm.

This module provides a single place to create DSPy LM instances,
ensuring consistent configuration across the entire codebase.
"""

from typing import Any

import dspy

from mind_swarm.agent.ai_execution.api_key_utils import load_api_key
from mind_swarm.core.logging import get_logger
from mind_swarm.services.ai_providers import AIProviderFactory

logger = get_logger(__name__)

# Constants
DEFAULT_MODEL_NAME = "meta-llama/llama-3.1-8b-instruct"
LITE_LM_PREFIX = "lite-lm/"


class DSPyLMFactory:
    """Factory for creating and configuring DSPy Language Models."""

    @staticmethod
    def create_lm(
        provider: str = "openrouter",
        model_name: str | None = None,
        api_key: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1000,
        max_reasoning_tokens: int | None = None,
        cache: bool = False,
        **kwargs: Any,
    ) -> dspy.LM:
        """
        Create a DSPy Language Model instance.

        Provider format determines routing:
        - "lite-lm/..." routes to DSPy's default LiteLLM provider
        - Everything else routes to Mind-Swarm providers

        Examples:
        - "openrouter/google/gemini-flash" -> Mind-Swarm OpenRouter provider
        - "lite-lm/openrouter/google/gemini-flash" -> DSPy LiteLLM provider
        - "openai/gpt-4" -> Mind-Swarm OpenAI provider (when implemented)
        - "lite-lm/claude/claude-3-haiku" -> DSPy LiteLLM provider

        Args:
            provider: Provider string (e.g., "openrouter", "lite-lm/openai")
            model_name: Optional model name to append to provider
            api_key: API key (defaults to environment)
            temperature: Sampling temperature (0.0-1.0)
            max_tokens: Maximum tokens to generate
            max_reasoning_tokens: Maximum reasoning tokens (if supported)
            cache: Whether to enable caching
            **kwargs: Additional provider-specific parameters

        Returns:
            Configured dspy.LM instance

        Raises:
            ValueError: If provider is not available
        """
        # Load API key if not provided
        if api_key is None:
            api_key = load_api_key()

        # Check if we should use LiteLLM (DSPy default)
        if provider.startswith(LITE_LM_PREFIX):
            # Strip the lite-lm/ prefix and use DSPy's default LM
            lite_lm_model = provider[len(LITE_LM_PREFIX) :]  # Remove "lite-lm/" prefix
            if model_name:
                # If model_name is also provided, append it
                lite_lm_model = f"{lite_lm_model}/{model_name}"

            logger.info(f"Creating DSPy LiteLLM provider with model: {lite_lm_model}")
            return dspy.LM(
                model=lite_lm_model,
                api_key=api_key,
                temperature=temperature,
                max_tokens=max_tokens,
                cache=cache,
                **kwargs,
            )

        else:
            # Use Mind-Swarm providers
            # Parse provider/model format
            if "/" in provider:
                # Provider includes model path (e.g., "openrouter/google/gemini-flash")
                parts = provider.split("/", 1)
                provider_name = parts[0]
                model_path = parts[1]

                # If model_name is also specified, append it
                if model_name:
                    full_model = f"{model_path}/{model_name}"
                else:
                    full_model = model_path
            else:
                # Simple provider name (e.g., "openrouter")
                provider_name = provider
                full_model = model_name or DEFAULT_MODEL_NAME

            # Check if Mind-Swarm provider is available
            if AIProviderFactory.is_dspy_provider_available(provider_name):
                logger.info(
                    f"Creating Mind-Swarm DSPy provider: {provider_name} with model: {full_model}"
                )

                return AIProviderFactory.create_dspy_lm(
                    provider_name=provider_name,
                    model=full_model,
                    api_key=api_key,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    max_reasoning_tokens=max_reasoning_tokens,
                    cache=cache,
                    **kwargs,
                )

            else:
                # Provider not implemented yet
                available = AIProviderFactory.list_dspy_providers()
                raise ValueError(
                    f"Provider '{provider_name}' not implemented in Mind-Swarm. "
                    f"Available providers: {available}. "
                    f"To use LiteLLM, prefix with 'lite-lm/' (e.g., 'lite-lm/{provider}')"
                )

    @staticmethod
    def create_from_config(config: dict[str, Any]) -> dspy.LM:
        """
        Create a DSPy LM from a configuration dictionary.

        Args:
            config: Configuration dictionary with keys like:
                - provider: Provider string
                - model_name: Model name
                - temperature: Temperature setting
                - max_tokens: Max tokens
                - max_reasoning_tokens: Max reasoning tokens
                - etc.

        Returns:
            Configured dspy.LM instance
        """
        # Extract known parameters
        provider = config.get("provider", "openrouter")
        model_name = config.get("model_name")
        temperature = config.get("temperature", 0.0)
        max_tokens = config.get("max_tokens", 1000)
        max_reasoning_tokens = config.get("max_reasoning_tokens")
        cache = config.get("cache", False)

        # Pass through any additional config as kwargs
        extra_kwargs = {
            k: v
            for k, v in config.items()
            if k
            not in [
                "provider",
                "model_name",
                "temperature",
                "max_tokens",
                "max_reasoning_tokens",
                "cache",
                "api_key",
            ]
        }

        return DSPyLMFactory.create_lm(
            provider=provider,
            model_name=model_name,
            temperature=temperature,
            max_tokens=max_tokens,
            max_reasoning_tokens=max_reasoning_tokens,
            cache=cache,
            **extra_kwargs,
        )

    @staticmethod
    def configure_dspy(
        provider: str = "openrouter", model_name: str | None = None, **kwargs: Any
    ) -> dspy.LM:
        """
        Create and configure DSPy with a language model.

        This is a convenience method that creates an LM and calls dspy.configure().

        Args:
            provider: Provider string
            model_name: Optional model name
            **kwargs: Additional parameters for LM creation

        Returns:
            The configured LM instance
        """
        lm = DSPyLMFactory.create_lm(provider, model_name, **kwargs)
        dspy.configure(lm=lm)
        logger.info(f"Configured DSPy with provider: {provider}, model: {model_name}")
        return lm
