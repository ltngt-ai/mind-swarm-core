from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, TypedDict

if TYPE_CHECKING:
    from mind_swarm.agent.config import AgentConfig
    from mind_swarm.core.logging import AgentNarrativeLogger


class AgentContext(TypedDict, total=False):
    """Context information about an agent for AI execution.

    This replaces the vague dict[str, Any] with explicit structure.
    All fields are optional since context may be partially populated.
    """

    project_id: str  # Project identifier (should always be present)
    agent_id: str  # Agent identifier (should always be present)
    agent_email: str  # Agent email address for communication
    user_email: str  # User email if agent is serving a user
    task_id: str  # Task identifier if agent is part of a task
    template_vars: dict[str, str]  # Template variables for prompt rendering
    narrative_logger: "AgentNarrativeLogger"  # Agent's own narrative logger


"""
Module: mindswarm/services/ai_execution/ai_config.py
Purpose: Configuration management and settings for AI execution

This module provides shared AI configuration classes for the Mind-Swarm system.

Key Components:
- BaseAIParams: Shared parameters used across all AI configurations
- AIExecutionConfig: Configuration for AI execution (loops, providers)

Usage:
    config = AIExecutionConfig(
        api_key="key",
        model_id="claude-3-5-sonnet-20241022",
        provider="openrouter"
    )

Related:
- ai_loop.py - Uses this config for AI execution
- ai_providers/ - Provider implementations
"""


@dataclass
class BaseAIParams:
    """Shared AI parameters used across all configurations.

    This contains the common parameters that appear in multiple config classes:
    model identification, provider settings, generation parameters, and reasoning configuration.
    As reasoning support expands, these parameters are available everywhere they're needed.
    """

    model_id: str  # Model identifier (e.g., "claude-3-5-sonnet-20241022", "gpt-4")
    provider: str = "openrouter"  # AI service provider
    temperature: float = 0.7  # Generation temperature (0.0-2.0)
    max_tokens: int | None = None  # Maximum tokens to generate

    # Reasoning parameters - available across all AI configurations as support expands
    max_reasoning_tokens: int | None = (
        None  # Maximum reasoning tokens (0 = exclude reasoning)
    )
    reasoning_strategy: str = "auto"  # "auto", "force", "disable"
    store_reasoning: bool = True  # Whether to store reasoning traces for analysis
    reasoning_format: str = "text"  # "text", "structured"

    def __post_init__(self) -> None:
        """Validate parameters after initialization."""
        if not (0.0 <= self.temperature <= 2.0):
            raise ValueError(
                f"temperature must be between 0.0 and 2.0, got {self.temperature}"
            )
        if self.max_tokens is not None and self.max_tokens <= 0:
            raise ValueError(f"max_tokens must be positive, got {self.max_tokens}")
        if not self.model_id.strip():
            raise ValueError("model_id cannot be empty")
        if not self.provider.strip():
            raise ValueError("provider cannot be empty")

        # Validate reasoning parameters
        if self.reasoning_strategy not in ["auto", "force", "disable"]:
            raise ValueError(
                f"reasoning_strategy must be 'auto', 'force', or 'disable', got {self.reasoning_strategy}"
            )
        if self.reasoning_format not in ["text", "structured"]:
            raise ValueError(
                f"reasoning_format must be 'text' or 'structured', got {self.reasoning_format}"
            )

    def should_enable_reasoning(self, model_supports_reasoning: bool = False) -> bool:
        """
        Determine if reasoning should be enabled based on strategy and model support.

        Args:
            model_supports_reasoning: Whether the current model supports reasoning

        Returns:
            True if reasoning should be enabled
        """
        if self.reasoning_strategy == "disable":
            return False
        elif self.reasoning_strategy == "force":
            return True
        elif self.reasoning_strategy == "auto":
            return model_supports_reasoning
        else:
            # Unknown strategy, default to auto behavior
            return model_supports_reasoning

    def get_reasoning_config(self) -> dict[str, Any]:
        """Get reasoning-specific configuration for API requests."""
        config: dict[str, Any] = {}

        if self.max_reasoning_tokens is not None:
            if self.max_reasoning_tokens == 0:
                config["reasoning"] = {"exclude": True}
            else:
                config["reasoning"] = {
                    "max_reasoning_tokens": self.max_reasoning_tokens
                }

        return config


@dataclass
class AIExecutionConfig(BaseAIParams):
    """
    Configuration for AI execution (loops, providers).

    Extends BaseAIParams with execution-specific settings like API credentials
    and provider settings. Used by AILoop and AI providers.
    All reasoning parameters are now inherited from BaseAIParams.

    Attributes:
        api_key: API key for the provider
        provider_settings: Provider-specific settings
    """

    api_key: str = ""  # Will be validated in __post_init__
    provider_settings: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        """Validate configuration after initialization."""
        super().__post_init__()  # Validate base parameters including reasoning

        if not self.api_key.strip():
            raise ValueError("api_key cannot be empty")

        if self.provider_settings is None:
            self.provider_settings = {}

    def __repr__(self) -> str:
        return f"AIExecutionConfig(provider='{self.provider}', model_id='{self.model_id}', reasoning='{self.reasoning_strategy}', ...)"

    @classmethod
    def from_agent_config(
        cls, agent_config: "AgentConfig", api_key: str
    ) -> "AIExecutionConfig":
        """Create AIExecutionConfig from AgentConfig.

        Args:
            agent_config: Agent configuration containing model and generation params
            api_key: API key for the provider

        Returns:
            New AIExecutionConfig instance
        """
        generation_params = agent_config.generation_params

        return cls(
            model_id=agent_config.model_name,
            provider=agent_config.provider,
            api_key=api_key,
            temperature=generation_params.get("temperature", 0.7),
            max_tokens=generation_params.get("max_tokens"),
            max_reasoning_tokens=generation_params.get("max_reasoning_tokens"),
            reasoning_strategy=generation_params.get("reasoning_strategy", "auto"),
            store_reasoning=generation_params.get("store_reasoning", True),
            reasoning_format=generation_params.get("reasoning_format", "text"),
            provider_settings=agent_config.api_settings.copy(),
        )

    @classmethod
    def from_yaml_config(
        cls, yaml_config: dict[str, Any], api_key: str, provider: str = "openrouter"
    ) -> "AIExecutionConfig":
        """Create AIExecutionConfig from YAML agent type configuration.

        Args:
            yaml_config: AI config from agent type YAML (e.g., ai_config section)
            api_key: API key for the provider
            provider: Provider to use (defaults to openrouter)

        Returns:
            New AIExecutionConfig instance
        """
        return cls(
            model_id=yaml_config.get("model", "gpt-3.5-turbo"),
            provider=provider,
            api_key=api_key,
            temperature=yaml_config.get("temperature", 0.7),
            max_tokens=yaml_config.get("max_tokens"),
        )


# No backward compatibility - use clear names for better code quality
