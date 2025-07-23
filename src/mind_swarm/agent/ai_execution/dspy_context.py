"""DSPy context management utilities for Mind-Swarm.

This module provides convenience functions for managing DSPy contexts
throughout the codebase, ensuring consistent usage patterns.
"""

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

import dspy

from mind_swarm.agent.ai_execution.dspy_lm_factory import DSPyLMFactory
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


@contextmanager
def dspy_lm_context(
    lm: dspy.LM | None = None,
    provider: str | None = None,
    model_name: str | None = None,
    **kwargs: Any,
) -> Generator[dspy.LM, None, None]:
    """
    Context manager for DSPy language model configuration.

    This provides a consistent way to temporarily configure DSPy with a specific LM.

    Args:
        lm: Pre-configured LM instance (takes precedence)
        provider: Provider string (used if lm is None)
        model_name: Model name (used if lm is None)
        **kwargs: Additional parameters for LM creation

    Yields:
        The language model instance being used

    Example:
        # Use with existing LM
        with dspy_lm_context(lm=my_lm) as lm:
            result = my_module.forward(...)

        # Create new LM for context
        with dspy_lm_context(provider="openrouter", model_name="llama-3") as lm:
            result = my_module.forward(...)
    """
    if lm is None:
        # Create LM using factory
        if provider is None:
            raise ValueError("Either 'lm' or 'provider' must be specified")

        lm = DSPyLMFactory.create_lm(provider=provider, model_name=model_name, **kwargs)
        logger.debug(f"Created temporary LM context with provider: {provider}")

    # Use dspy.context (not dspy.settings.context)
    with dspy.context(lm=lm):
        yield lm


@contextmanager
def dspy_settings_context(**settings: Any) -> Generator[None, None, None]:
    """
    Context manager for temporary DSPy settings.

    This is a wrapper around dspy.settings.context for consistency.

    Args:
        **settings: DSPy settings to apply temporarily

    Example:
        with dspy_settings_context(lm=my_lm, temperature=0.7):
            result = my_module.forward(...)
    """
    with dspy.settings.context(**settings):
        yield


def get_or_create_lm(
    config: dict[str, Any] | None = None,
    provider: str | None = None,
    model_name: str | None = None,
    **kwargs: Any,
) -> dspy.LM:
    """
    Get current DSPy LM or create a new one.

    This function checks if DSPy is already configured with an LM,
    and returns it. Otherwise, creates a new LM using the factory.

    Args:
        config: Configuration dict (takes precedence)
        provider: Provider string
        model_name: Model name
        **kwargs: Additional LM parameters

    Returns:
        DSPy language model instance
    """
    # Check if DSPy already has an LM configured
    if hasattr(dspy.settings, "lm") and dspy.settings.lm is not None:
        logger.debug("Using existing DSPy LM from settings")
        return dspy.settings.lm

    # Create new LM
    if config:
        logger.debug("Creating LM from config")
        return DSPyLMFactory.create_from_config(config)
    elif provider:
        logger.debug(f"Creating LM with provider: {provider}")
        return DSPyLMFactory.create_lm(
            provider=provider, model_name=model_name, **kwargs
        )
    else:
        # Default to openrouter
        logger.debug("Creating default OpenRouter LM")
        return DSPyLMFactory.create_lm(provider="openrouter", **kwargs)
