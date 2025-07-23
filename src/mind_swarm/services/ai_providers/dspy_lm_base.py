"""Base class for DSPy Language Model providers in Mind-Swarm."""

from abc import ABC, abstractmethod
from typing import Any

import dspy


class MindSwarmDSPyLM(dspy.LM, ABC):
    """
    Base class for Mind-Swarm DSPy Language Model providers.

    This class extends dspy.LM to provide integration with Mind-Swarm's
    AI provider infrastructure while maintaining DSPy compatibility.
    """

    def __init__(self, model: str, cache: bool = False, **kwargs: Any):
        """
        Initialize the Mind-Swarm DSPy LM provider.

        Args:
            model: Model identifier
            cache: Whether to enable caching
            **kwargs: Additional provider-specific arguments
        """
        super().__init__(model=model, cache=cache, **kwargs)
        self.provider_name = "base"

    @abstractmethod
    def get_provider_info(self) -> dict[str, Any]:
        """
        Get information about the provider.

        Returns:
            Dictionary containing provider information
        """
        pass

    def inspect_history(self, n: int = 1) -> list[dict[str, Any]]:
        """
        Inspect the last n interactions with the model.

        Args:
            n: Number of recent interactions to return

        Returns:
            List of interaction dictionaries
        """
        if hasattr(self, "history") and self.history:
            return list(self.history[-n:])  # Ensure we return a list
        return []

    def get_model_info(self) -> dict[str, Any]:
        """
        Get information about the current model configuration.

        Returns:
            Dictionary containing model information
        """
        return {
            "model": self.model,
            "provider": self.provider_name,
            "cache_enabled": self.cache,
            "kwargs": self.kwargs,
        }
