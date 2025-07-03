"""Configuration Override System.

This module provides runtime override capabilities for AI configurations,
allowing dynamic provider and model switching without restarting agents.

This is a system-wide capability that can be used by any part of Mind-Swarm
that needs to apply configuration overrides.
"""

import threading
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class OverrideScope(Enum):
    """Scope of configuration override."""

    GLOBAL = "global"  # Affects all agents
    PROJECT = "project"  # Affects all agents in a project
    AGENT = "agent"  # Affects specific agent
    REQUEST = "request"  # Affects single request


@dataclass
class OverrideConfig:
    """Configuration override settings."""

    provider: str | None = None
    model_id: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    reasoning_strategy: str | None = None
    additional_params: dict[str, Any] = field(default_factory=dict)

    def apply_to_config(self, config: dict[str, Any]) -> dict[str, Any]:
        """Apply overrides to a configuration dictionary.

        Args:
            config: Original configuration

        Returns:
            New configuration with overrides applied
        """
        result = config.copy()

        if self.provider is not None:
            result["provider"] = self.provider
            logger.debug(
                f"Override provider: {config.get('provider')} -> {self.provider}"
            )

        if self.model_id is not None:
            result["model_id"] = self.model_id
            logger.debug(f"Override model: {config.get('model_id')} -> {self.model_id}")

        if self.temperature is not None:
            result["temperature"] = self.temperature

        if self.max_tokens is not None:
            result["max_tokens"] = self.max_tokens

        if self.reasoning_strategy is not None:
            result["reasoning_strategy"] = self.reasoning_strategy

        # Apply additional parameters
        result.update(self.additional_params)

        return result

    def merge(self, other: "OverrideConfig") -> "OverrideConfig":
        """Merge with another override config (other takes precedence).

        Args:
            other: Override config to merge with

        Returns:
            New merged override config
        """
        merged_params = self.additional_params.copy()
        merged_params.update(other.additional_params)

        return OverrideConfig(
            provider=other.provider if other.provider is not None else self.provider,
            model_id=other.model_id if other.model_id is not None else self.model_id,
            temperature=(
                other.temperature if other.temperature is not None else self.temperature
            ),
            max_tokens=(
                other.max_tokens if other.max_tokens is not None else self.max_tokens
            ),
            reasoning_strategy=(
                other.reasoning_strategy
                if other.reasoning_strategy is not None
                else self.reasoning_strategy
            ),
            additional_params=merged_params,
        )


class ConfigOverrideManager:
    """Manages configuration overrides at different scopes.

    This is a thread-safe singleton that manages overrides globally.
    """

    _instance = None
    _lock = threading.Lock()

    def __new__(cls) -> "ConfigOverrideManager":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False  # type: ignore[has-type]
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:  # type: ignore[has-type]
            return

        self._initialized = True
        self._overrides: dict[str, OverrideConfig] = {}
        self._thread_local = threading.local()
        logger.info("ConfigOverrideManager initialized")

    def set_override(
        self, scope: OverrideScope, scope_id: str, override: OverrideConfig
    ) -> None:
        """Set an override for a specific scope.

        Args:
            scope: Scope of the override
            scope_id: Identifier for the scope (e.g., project_id, agent_id)
            override: Override configuration
        """
        key = f"{scope.value}:{scope_id}"
        self._overrides[key] = override
        logger.info(
            f"Set override for {key}: provider={override.provider}, model={override.model_id}"
        )

    def remove_override(self, scope: OverrideScope, scope_id: str) -> None:
        """Remove an override for a specific scope.

        Args:
            scope: Scope of the override
            scope_id: Identifier for the scope
        """
        key = f"{scope.value}:{scope_id}"
        if key in self._overrides:
            del self._overrides[key]
            logger.info(f"Removed override for {key}")

    def get_override(
        self, scope: OverrideScope, scope_id: str
    ) -> OverrideConfig | None:
        """Get override for a specific scope.

        Args:
            scope: Scope of the override
            scope_id: Identifier for the scope

        Returns:
            Override config if exists
        """
        key = f"{scope.value}:{scope_id}"
        return self._overrides.get(key)

    def get_effective_override(
        self, project_id: str | None = None, agent_id: str | None = None
    ) -> OverrideConfig | None:
        """Get the effective override considering all scopes.

        Precedence: Request > Agent > Project > Global

        Args:
            project_id: Project identifier
            agent_id: Agent identifier

        Returns:
            Merged override config or None
        """
        # Start with global override
        result = self.get_override(OverrideScope.GLOBAL, "default")

        # Apply project override
        if project_id:
            project_override = self.get_override(OverrideScope.PROJECT, project_id)
            if project_override:
                result = result.merge(project_override) if result else project_override

        # Apply agent override
        if agent_id:
            agent_override = self.get_override(OverrideScope.AGENT, agent_id)
            if agent_override:
                result = result.merge(agent_override) if result else agent_override

        # Apply request override (thread-local)
        request_override = getattr(self._thread_local, "request_override", None)
        if request_override:
            result = result.merge(request_override) if result else request_override

        return result

    @contextmanager
    def request_override(self, override: OverrideConfig) -> Generator[None, None, None]:
        """Context manager for request-scoped overrides.

        Usage:
            manager = ConfigOverrideManager()
            with manager.request_override(OverrideConfig(provider="anthropic")):
                # All AI calls in this context use anthropic provider
                agent.process()
        """
        old_override = getattr(self._thread_local, "request_override", None)
        self._thread_local.request_override = override
        try:
            logger.debug(f"Applied request override: {override}")
            yield
        finally:
            self._thread_local.request_override = old_override

    def apply_overrides(
        self,
        config: dict[str, Any],
        project_id: str | None = None,
        agent_id: str | None = None,
    ) -> dict[str, Any]:
        """Apply all applicable overrides to a configuration.

        Args:
            config: Original configuration
            project_id: Project identifier
            agent_id: Agent identifier

        Returns:
            Configuration with overrides applied
        """
        override = self.get_effective_override(project_id, agent_id)
        if override:
            return override.apply_to_config(config)
        return config

    def clear_all_overrides(self) -> None:
        """Clear all overrides (useful for testing)."""
        self._overrides.clear()
        logger.info("Cleared all configuration overrides")


# Global instance
_override_manager = ConfigOverrideManager()


def get_override_manager() -> ConfigOverrideManager:
    """Get the global override manager instance."""
    return _override_manager


# Convenience functions
def set_global_override(
    provider: str | None = None, model_id: str | None = None, **kwargs: Any
) -> None:
    """Set a global override affecting all agents.

    Args:
        provider: Override provider
        model_id: Override model
        **kwargs: Additional override parameters
    """
    override = OverrideConfig(provider=provider, model_id=model_id, **kwargs)
    get_override_manager().set_override(OverrideScope.GLOBAL, "default", override)


def set_project_override(
    project_id: str,
    provider: str | None = None,
    model_id: str | None = None,
    **kwargs: Any,
) -> None:
    """Set an override for all agents in a project.

    Args:
        project_id: Project identifier
        provider: Override provider
        model_id: Override model
        **kwargs: Additional override parameters
    """
    override = OverrideConfig(provider=provider, model_id=model_id, **kwargs)
    get_override_manager().set_override(OverrideScope.PROJECT, project_id, override)


def set_agent_override(
    agent_id: str,
    provider: str | None = None,
    model_id: str | None = None,
    **kwargs: Any,
) -> None:
    """Set an override for a specific agent.

    Args:
        agent_id: Agent identifier
        provider: Override provider
        model_id: Override model
        **kwargs: Additional override parameters
    """
    override = OverrideConfig(provider=provider, model_id=model_id, **kwargs)
    get_override_manager().set_override(OverrideScope.AGENT, agent_id, override)


@contextmanager
def temporary_override(
    provider: str | None = None, model_id: str | None = None, **kwargs: Any
) -> Generator[None, None, None]:
    """Temporarily override configuration for the current context.

    Usage:
        with temporary_override(provider="anthropic", model_id="claude-3-opus"):
            # All AI calls here use the override
            result = agent.process()
    """
    override = OverrideConfig(provider=provider, model_id=model_id, **kwargs)
    with get_override_manager().request_override(override):
        yield


# Aliases for backward compatibility
ProviderOverride = OverrideConfig
ModelOverride = OverrideConfig
