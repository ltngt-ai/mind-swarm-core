"""Validated AIConfig implementation using Pydantic schemas.

This module provides a drop-in replacement for AIConfig that uses
Pydantic validation while maintaining backward compatibility.
"""

import logging
from typing import Any, Literal, cast

from pydantic import SecretStr, ValidationError

from mindswarm.schemas.ai_config_schema import AIConfigSchema, ReasoningConfig

logger = logging.getLogger(__name__)


class ValidatedAIConfig:
    """AIConfig with Pydantic validation.

    This class provides the same interface as the original AIConfig
    but uses Pydantic validation under the hood.
    """

    def __init__(
        self,
        api_key: str,
        model_id: str,
        provider: str = "openrouter",
        temperature: float = 0.7,
        max_tokens: int | None = None,
        max_reasoning_tokens: int | None = None,
        reasoning_strategy: str = "auto",
        store_reasoning: bool = True,
        reasoning_format: str = "text",
        provider_settings: dict[str, Any] | None = None,
        **kwargs: Any,
    ):
        """Initialize with validation.

        Maintains the same signature as AIConfig for compatibility.
        """
        # Build reasoning config with proper typing
        reasoning = ReasoningConfig(
            strategy=cast(Literal["auto", "force", "disable"], reasoning_strategy),
            max_tokens=max_reasoning_tokens,
            store_traces=store_reasoning,
            format_preference=cast(Literal["text", "structured"], reasoning_format),
        )

        # Create validated schema
        try:
            self._schema = AIConfigSchema(
                provider=provider,
                api_key=SecretStr(api_key),
                model_id=model_id,
                temperature=temperature,
                max_tokens=max_tokens,
                reasoning=reasoning,
                provider_settings=provider_settings or {},
                **kwargs,
            )
        except ValidationError as e:
            logger.error(f"Invalid AI configuration: {e}")
            raise ValueError(f"Invalid AI configuration: {e}") from e

        # Set attributes for compatibility
        self._update_attributes()

    def _update_attributes(self) -> None:
        """Update attributes from schema for backward compatibility."""
        self.provider = self._schema.provider
        self.api_key = self._schema.api_key.get_secret_value()
        self.model_id = self._schema.model_id
        self.temperature = self._schema.temperature
        self.max_tokens = self._schema.max_tokens

        # Reasoning attributes
        self.max_reasoning_tokens = self._schema.reasoning.max_tokens
        self.reasoning_strategy = self._schema.reasoning.strategy
        self.store_reasoning = self._schema.reasoning.store_traces
        self.reasoning_format = self._schema.reasoning.format_preference

        self.provider_settings = self._schema.provider_settings

        # Optional attributes
        if self._schema.top_p is not None:
            self.top_p = self._schema.top_p
        if self._schema.frequency_penalty is not None:
            self.frequency_penalty = self._schema.frequency_penalty
        if self._schema.presence_penalty is not None:
            self.presence_penalty = self._schema.presence_penalty
        if self._schema.stop_sequences:
            self.stop_sequences = self._schema.stop_sequences

    def should_enable_reasoning(self, model_supports_reasoning: bool = False) -> bool:
        """Determine if reasoning should be enabled based on strategy and model support."""
        return self._schema.should_enable_reasoning(model_supports_reasoning)

    def get_reasoning_config(self) -> dict[str, Any]:
        """Get reasoning-specific configuration for API requests."""
        return self._schema.get_reasoning_config()

    def validate(self) -> bool:
        """Validate the current configuration.

        Returns:
            True if valid, False otherwise
        """
        try:
            # Re-validate by creating a new schema
            self._schema = AIConfigSchema.from_legacy_config(self.to_dict())
            return True
        except ValidationError as e:
            logger.error(f"Configuration validation failed: {e}")
            return False

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary format."""
        return self._schema.to_legacy_config()

    def update(self, **kwargs: Any) -> "ValidatedAIConfig":
        """Update configuration with validation.

        Returns:
            New ValidatedAIConfig instance with updated values
        """
        # Get current values
        current = self.to_dict()

        # Update with new values
        current.update(kwargs)

        # Create new instance with validation
        return ValidatedAIConfig(**current)

    def __repr__(self) -> str:
        return f"ValidatedAIConfig(provider='{self.provider}', model_id='{self.model_id}', reasoning='{self.reasoning_strategy}', ...)"

    @classmethod
    def from_dict(cls, config: dict[str, Any]) -> "ValidatedAIConfig":
        """Create from dictionary configuration."""
        return cls(**config)

    @classmethod
    def from_schema(cls, schema: AIConfigSchema) -> "ValidatedAIConfig":
        """Create from Pydantic schema."""
        config_dict = schema.to_legacy_config()
        return cls(**config_dict)


# Alias for backward compatibility
AIConfigValidated = ValidatedAIConfig
