"""Pydantic schema for AI configuration validation.

This module provides strict validation for AI configurations used across Mind-Swarm.
It ensures all AI provider settings are valid before being used by agents.
"""

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic.types import SecretStr


class ReasoningConfig(BaseModel):
    """Configuration for reasoning capabilities."""

    strategy: Literal["auto", "force", "disable"] = Field(
        default="auto",
        description="Strategy for enabling reasoning: auto (based on model), force (always), disable (never)",
    )
    max_tokens: int | None = Field(
        default=None,
        ge=0,
        le=100000,
        description="Maximum reasoning tokens (0 = exclude reasoning from output)",
    )
    store_traces: bool = Field(
        default=True, description="Whether to store reasoning traces for analysis"
    )
    format_preference: Literal["text", "structured"] = Field(
        default="text", description="Preferred format for reasoning output"
    )


class AIConfigSchema(BaseModel):
    """Validated AI configuration schema.

    This schema ensures all AI configurations are valid and consistent
    across different providers and use cases.
    """

    # Core configuration
    provider: str = Field(
        default="openrouter",
        description="AI service provider (e.g., openrouter, claude_max, anthropic)",
    )
    model_id: str = Field(
        ...,
        min_length=1,
        description="Model identifier (e.g., claude-3-5-sonnet-20241022)",
    )
    api_key: SecretStr = Field(
        ..., min_length=1, description="API key for the provider (stored securely)"
    )

    # Generation parameters
    temperature: float = Field(
        default=0.7,
        ge=0.0,
        le=2.0,
        description="Generation temperature (0.0 = deterministic, 2.0 = very creative)",
    )
    max_tokens: int | None = Field(
        default=None,
        ge=1,
        le=200000,
        description="Maximum tokens to generate (provider-specific limits apply)",
    )

    # Reasoning configuration
    reasoning: ReasoningConfig = Field(
        default_factory=ReasoningConfig,
        description="Configuration for reasoning capabilities",
    )

    # Provider-specific settings
    provider_settings: dict[str, Any] = Field(
        default_factory=dict,
        description="Provider-specific settings (e.g., custom endpoints, headers)",
    )

    # Additional parameters
    top_p: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Nucleus sampling parameter"
    )
    frequency_penalty: float | None = Field(
        default=None,
        ge=-2.0,
        le=2.0,
        description="Frequency penalty for token repetition",
    )
    presence_penalty: float | None = Field(
        default=None,
        ge=-2.0,
        le=2.0,
        description="Presence penalty for token repetition",
    )
    stop_sequences: list[str] | None = Field(
        default=None, max_length=10, description="Stop sequences for generation"
    )

    model_config = {
        "json_schema_extra": {
            "example": {
                "provider": "openrouter",
                "model_id": "claude-3-5-sonnet-20241022",
                "api_key": "sk-or-v1-...",
                "temperature": 0.7,
                "max_tokens": 4096,
                "reasoning": {
                    "strategy": "auto",
                    "max_tokens": 10000,
                    "store_traces": True,
                },
            }
        }
    }

    @field_validator("provider")  # type: ignore[misc]
    @classmethod
    def validate_provider(cls, v: str) -> str:
        """Validate provider is supported."""
        supported = ["openrouter", "anthropic", "openai"]
        if v not in supported:
            # Allow unknown providers but log warning
            import logging

            logging.getLogger(__name__).warning(
                f"Unknown AI provider '{v}'. Supported providers: {supported}"
            )
        return v

    @field_validator("model_id")  # type: ignore[misc]
    @classmethod
    def validate_model_id(cls, v: str) -> str:
        """Validate model ID format."""
        # Basic validation - just ensure it's not empty and has reasonable format
        if not v or v.isspace():
            raise ValueError("Model ID cannot be empty")
        if len(v) > 100:
            raise ValueError("Model ID too long (max 100 characters)")
        return v

    @model_validator(mode="after")  # type: ignore[misc]
    def validate_token_limits(self) -> "AIConfigSchema":
        """Validate token limits are reasonable."""
        if self.max_tokens and self.reasoning.max_tokens:
            total = self.max_tokens + self.reasoning.max_tokens
            if total > 200000:
                # Warning but don't fail - some models support very large contexts
                import logging

                logging.getLogger(__name__).warning(
                    f"Total token limit ({total}) exceeds typical limits. "
                    "Ensure your model and provider support this."
                )
        return self

    def to_legacy_config(self) -> dict[str, Any]:
        """Convert to legacy AIConfig format for backward compatibility."""
        return {
            "provider": self.provider,
            "api_key": self.api_key.get_secret_value(),
            "model_id": self.model_id,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "max_reasoning_tokens": self.reasoning.max_tokens,
            "reasoning_strategy": self.reasoning.strategy,
            "store_reasoning": self.reasoning.store_traces,
            "reasoning_format": self.reasoning.format_preference,
            "provider_settings": self.provider_settings,
            # Include optional parameters if set
            **({"top_p": self.top_p} if self.top_p is not None else {}),
            **(
                {"frequency_penalty": self.frequency_penalty}
                if self.frequency_penalty is not None
                else {}
            ),
            **(
                {"presence_penalty": self.presence_penalty}
                if self.presence_penalty is not None
                else {}
            ),
            **({"stop_sequences": self.stop_sequences} if self.stop_sequences else {}),
        }

    @classmethod
    def from_legacy_config(cls, config: dict[str, Any]) -> "AIConfigSchema":
        """Create from legacy AIConfig format."""
        # Extract reasoning config
        reasoning = ReasoningConfig(
            strategy=config.get("reasoning_strategy", "auto"),
            max_tokens=config.get("max_reasoning_tokens"),
            store_traces=config.get("store_reasoning", True),
            format_preference=config.get("reasoning_format", "text"),
        )

        # Build new config
        return cls(
            provider=config.get("provider", "openrouter"),
            model_id=config["model_id"],
            api_key=config["api_key"],
            temperature=config.get("temperature", 0.7),
            max_tokens=config.get("max_tokens"),
            reasoning=reasoning,
            provider_settings=config.get("provider_settings", {}),
            top_p=config.get("top_p"),
            frequency_penalty=config.get("frequency_penalty"),
            presence_penalty=config.get("presence_penalty"),
            stop_sequences=config.get("stop_sequences"),
        )

    def should_enable_reasoning(self, model_supports_reasoning: bool = False) -> bool:
        """Determine if reasoning should be enabled based on strategy and model support."""
        if self.reasoning.strategy == "disable":
            return False
        elif self.reasoning.strategy == "force":
            return True
        else:  # self.reasoning.strategy == "auto"
            return model_supports_reasoning

    def get_reasoning_config(self) -> dict[str, Any]:
        """Get reasoning-specific configuration for API requests."""
        config: dict[str, Any] = {}

        if self.reasoning.max_tokens is not None:
            if self.reasoning.max_tokens == 0:
                config["reasoning"] = {"exclude": True}
            else:
                config["reasoning"] = {
                    "max_reasoning_tokens": self.reasoning.max_tokens,
                    "exclude": False,
                }

        return config
