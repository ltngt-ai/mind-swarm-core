"""
AI model capability system for Mind-Swarm.

This module provides interfaces for AI model capabilities that will be
populated by runtime AI providers. The actual capabilities are defined
by the AI provider implementations loaded at runtime.
"""

from typing import Any, Optional, Protocol


class AIModelCapabilityProvider(Protocol):
    """Protocol for AI providers to implement AI model capability reporting."""

    def get_ai_model_capabilities(self, model_id: str) -> dict[str, Any]:
        """Get capabilities for a specific AI model.

        Returns dict with keys like:
        - multi_tool: bool
        - parallel_tools: bool
        - max_tools_per_turn: int
        - structured_output: bool
        - supports_reasoning: bool
        - supports_vision: bool
        - quirks: Dict[str, bool]
        """
        ...

    def list_supported_ai_models(self) -> list[str]:
        """List all AI models this provider supports."""
        ...


class AIModelCapabilityRegistry:
    """Registry for AI model capabilities from all loaded providers.

    This registry is populated at runtime as AI providers are loaded
    from runtime repositories. Each provider can register its supported
    AI models and their capabilities.
    """

    def __init__(self) -> None:
        self._providers: dict[str, AIModelCapabilityProvider] = {}
        self._capability_cache: dict[str, dict[str, Any]] = {}

    def register_provider(
        self, provider_name: str, provider: AIModelCapabilityProvider
    ) -> None:
        """Register a capability provider (called by AI provider at load time)."""
        self._providers[provider_name] = provider
        # Clear cache when new provider is registered
        self._capability_cache.clear()

    def get_ai_model_capabilities(self, model_id: str) -> dict[str, Any]:
        """Get capabilities for an AI model from any registered provider.

        Returns default minimal capabilities if model not found.
        """
        # Check cache first
        if model_id in self._capability_cache:
            return self._capability_cache[model_id]

        # Query all providers
        for provider in self._providers.values():
            try:
                caps = provider.get_ai_model_capabilities(model_id)
                if caps:
                    self._capability_cache[model_id] = caps
                    return caps
            except Exception:
                # Provider doesn't support this model
                continue

        # Return safe defaults
        return {
            "multi_tool": False,
            "parallel_tools": False,
            "max_tools_per_turn": 1,
            "structured_output": False,
            "supports_reasoning": False,
            "supports_vision": False,
            "quirks": {},
        }

    def supports_multi_tool(self, model_id: str) -> bool:
        """Check if AI model supports multiple tool calls."""
        caps = self.get_ai_model_capabilities(model_id)
        return bool(caps.get("multi_tool", False))

    def supports_structured_output(self, model_id: str) -> bool:
        """Check if AI model supports structured output."""
        caps = self.get_ai_model_capabilities(model_id)
        return bool(caps.get("structured_output", False))

    def has_quirk(self, model_id: str, quirk_name: str) -> bool:
        """Check if AI model has a specific quirk."""
        caps = self.get_ai_model_capabilities(model_id)
        quirks = caps.get("quirks", {})
        return bool(quirks.get(quirk_name, False))


# Global registry instance
_registry = AIModelCapabilityRegistry()


def get_ai_model_capability_registry() -> AIModelCapabilityRegistry:
    """Get the global AI model capability registry."""
    return _registry


# Convenience functions that use the global registry
def get_ai_model_capabilities(model_id: str) -> dict[str, Any]:
    """Get capabilities for an AI model."""
    return _registry.get_ai_model_capabilities(model_id)


def supports_multi_tool(model_id: str) -> bool:
    """Check if AI model supports multiple tool calls."""
    return _registry.supports_multi_tool(model_id)


def supports_structured_output(model_id: str) -> bool:
    """Check if AI model supports structured output."""
    return _registry.supports_structured_output(model_id)


def has_quirk(model_id: str, quirk_name: str) -> bool:
    """Check if AI model has a specific quirk."""
    return _registry.has_quirk(model_id, quirk_name)
