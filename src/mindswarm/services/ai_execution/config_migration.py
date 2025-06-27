"""Migration utility for transitioning to validated AI configurations.

This module provides utilities to migrate from the old AIConfig to the new
validated configuration system while maintaining backward compatibility.
"""
from typing import Any, Union
import logging
from mindswarm.services.ai_execution.ai_config import AIConfig
from mindswarm.services.ai_execution.ai_config_validated import ValidatedAIConfig
from mindswarm.schemas.ai_config_schema import AIConfigSchema

logger = logging.getLogger(__name__)


def migrate_config(config: Union[AIConfig, dict[str, Any], AIConfigSchema]) -> ValidatedAIConfig:
    """Migrate any configuration format to ValidatedAIConfig.
    
    Args:
        config: Configuration in any supported format
        
    Returns:
        ValidatedAIConfig instance
        
    Raises:
        ValueError: If configuration is invalid
    """
    if isinstance(config, ValidatedAIConfig):
        # Already migrated
        return config
    
    elif isinstance(config, AIConfig):
        # Migrate from legacy AIConfig
        logger.info("Migrating legacy AIConfig to validated configuration")
        return ValidatedAIConfig(
            api_key=config.api_key,
            model_id=config.model_id,
            provider=config.provider,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
            max_reasoning_tokens=config.max_reasoning_tokens,
            reasoning_strategy=config.reasoning_strategy,
            store_reasoning=config.store_reasoning,
            reasoning_format=config.reasoning_format,
            provider_settings=config.provider_settings
        )
    
    elif isinstance(config, dict):
        # Migrate from dictionary
        logger.info("Creating validated configuration from dictionary")
        return ValidatedAIConfig.from_dict(config)
    
    elif isinstance(config, AIConfigSchema):
        # Migrate from Pydantic schema
        logger.info("Creating validated configuration from schema")
        return ValidatedAIConfig.from_schema(config)
    
    else:
        raise ValueError(f"Unsupported configuration type: {type(config)}")


def validate_existing_config(config: AIConfig) -> tuple[bool, list[str]]:
    """Validate an existing AIConfig and return validation results.
    
    Args:
        config: Existing AIConfig to validate
        
    Returns:
        Tuple of (is_valid, error_messages)
    """
    errors = []
    
    try:
        # Try to create a validated config
        _ = migrate_config(config)
        return True, []
    except ValueError as e:
        errors.append(str(e))
    
    # Additional custom validations
    if config.temperature < 0 or config.temperature > 2:
        errors.append(f"Temperature {config.temperature} out of range [0, 2]")
    
    if config.max_tokens and config.max_tokens > 200000:
        errors.append(f"Max tokens {config.max_tokens} exceeds typical limits")
    
    if config.reasoning_strategy not in ["auto", "force", "disable"]:
        errors.append(f"Invalid reasoning strategy: {config.reasoning_strategy}")
    
    return len(errors) == 0, errors


# Compatibility shim - make ValidatedAIConfig available as AIConfig
def create_config(**kwargs) -> ValidatedAIConfig:
    """Create a validated AI configuration.
    
    This is a factory function that always returns a validated configuration.
    """
    return ValidatedAIConfig(**kwargs)


# Alias for backward compatibility
migrate_to_validated_config = migrate_config


# Example usage for migration
if __name__ == "__main__":
    # Example: Migrate legacy config
    legacy = AIConfig(
        api_key="test-key",
        model_id="claude-3-5-sonnet",
        temperature=0.8
    )
    
    validated = migrate_config(legacy)
    print(f"Migrated config: {validated}")
    
    # Example: Validate existing config
    is_valid, errors = validate_existing_config(legacy)
    if is_valid:
        print("Configuration is valid")
    else:
        print(f"Configuration errors: {errors}")