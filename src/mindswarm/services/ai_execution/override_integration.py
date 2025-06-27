"""Integration of override system with AI execution.

This module provides the integration layer between the override system
and the actual AI service execution.
"""
from typing import Optional, Dict, Any, Union, List
from mindswarm.services.ai_execution.ai_config import AIConfig
from mindswarm.services.ai_execution.ai_config_validated import ValidatedAIConfig
from mindswarm.services.ai_execution.config_override import get_override_manager
from mindswarm.services.ai_providers.base import AIService
from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


class OverrideAwareAIService:
    """Wrapper for AIService that applies configuration overrides.
    
    This wrapper intercepts AI service calls and applies any active
    configuration overrides before execution.
    """
    
    def __init__(
        self,
        base_config: Union[AIConfig, ValidatedAIConfig, Dict[str, Any]],
        project_id: Optional[str] = None,
        agent_id: Optional[str] = None
    ):
        """Initialize with base configuration and scope identifiers.
        
        Args:
            base_config: Base AI configuration
            project_id: Project identifier for project-scoped overrides
            agent_id: Agent identifier for agent-scoped overrides
        """
        self.base_config = base_config
        self.project_id = project_id
        self.agent_id = agent_id
        self._override_manager = get_override_manager()
        
        # Cache for provider instances
        self._provider_cache: Dict[str, AIService] = {}
        
        logger.info(
            f"Initialized OverrideAwareAIService for project={project_id}, agent={agent_id}"
        )
    
    def _get_effective_config(self) -> Dict[str, Any]:
        """Get the effective configuration with overrides applied."""
        # Convert base config to dict
        if isinstance(self.base_config, dict):
            config_dict = self.base_config.copy()
        elif isinstance(self.base_config, ValidatedAIConfig):
            config_dict = self.base_config.to_dict()
        elif isinstance(self.base_config, AIConfig):
            config_dict = {
                "provider": self.base_config.provider,
                "api_key": self.base_config.api_key,
                "model_id": self.base_config.model_id,
                "temperature": self.base_config.temperature,
                "max_tokens": self.base_config.max_tokens,
                "max_reasoning_tokens": self.base_config.max_reasoning_tokens,
                "reasoning_strategy": self.base_config.reasoning_strategy,
                "store_reasoning": self.base_config.store_reasoning,
                "reasoning_format": self.base_config.reasoning_format,
                "provider_settings": self.base_config.provider_settings,
            }
        else:
            raise ValueError(f"Unsupported config type: {type(self.base_config)}")
        
        # Apply overrides
        return self._override_manager.apply_overrides(
            config_dict,
            project_id=self.project_id,
            agent_id=self.agent_id
        )
    
    def _get_provider(self, config: Dict[str, Any]) -> AIService:
        """Get or create provider instance for the given configuration.
        
        Uses caching to avoid recreating providers unnecessarily.
        """
        provider_name = config["provider"]
        cache_key = f"{provider_name}:{config.get('model_id', 'default')}"
        
        if cache_key not in self._provider_cache:
            logger.info(f"Creating new provider instance: {cache_key}")
            # Import here to avoid circular import
            from mindswarm.services.ai_providers.factory import AIProviderFactory
            provider = AIProviderFactory.create_provider(provider_name, config)
            self._provider_cache[cache_key] = provider
        
        return self._provider_cache[cache_key]
    
    async def stream_chat_completion(self, messages, tools=None, **kwargs):
        """Stream chat completion with overrides applied."""
        config = self._get_effective_config()
        
        # Override model if specified in kwargs
        if "model" in kwargs:
            config["model_id"] = kwargs.pop("model")
        
        provider = self._get_provider(config)
        
        # Apply config parameters to kwargs
        if "temperature" not in kwargs and "temperature" in config:
            kwargs["temperature"] = config["temperature"]
        if "max_tokens" not in kwargs and "max_tokens" in config:
            kwargs["max_tokens"] = config["max_tokens"]
        
        async for chunk in provider.stream_chat_completion(messages, tools, **kwargs):
            yield chunk
    
    def call_chat_completion(self, messages, model=None, params=None, tools=None, response_format=None):
        """Call chat completion with overrides applied."""
        config = self._get_effective_config()
        
        # Override model if specified
        if model:
            config["model_id"] = model
        
        provider = self._get_provider(config)
        
        # Merge params with config
        if params is None:
            params = {}
        if "temperature" not in params and "temperature" in config:
            params["temperature"] = config["temperature"]
        if "max_tokens" not in params and "max_tokens" in config:
            params["max_tokens"] = config["max_tokens"]
        
        return provider.call_chat_completion(
            messages,
            model=config.get("model_id"),
            params=params,
            tools=tools,
            response_format=response_format
        )
    
    def get_current_config(self) -> Dict[str, Any]:
        """Get the current effective configuration (useful for debugging)."""
        return self._get_effective_config()
    
    def clear_cache(self) -> None:
        """Clear the provider cache (useful when changing API keys)."""
        self._provider_cache.clear()
        logger.info("Cleared provider cache")
    
    def list_models(self) -> List[Dict[str, Any]]:
        """List available models from the provider if supported."""
        config = self._get_effective_config()
        provider = self._get_provider(config)
        
        if hasattr(provider, 'list_models'):
            return provider.list_models()
        else:
            logger.debug(f"Provider {config['provider']} doesn't support list_models")
            return []


def create_override_aware_service(
    config: Union[AIConfig, ValidatedAIConfig, Dict[str, Any]],
    project_id: Optional[str] = None,
    agent_id: Optional[str] = None
) -> OverrideAwareAIService:
    """Factory function to create an override-aware AI service.
    
    Args:
        config: Base AI configuration
        project_id: Project identifier
        agent_id: Agent identifier
        
    Returns:
        OverrideAwareAIService instance
    """
    return OverrideAwareAIService(config, project_id, agent_id)


def apply_overrides_to_config(
    config: Dict[str, Any],
    project_id: Optional[str] = None,
    agent_id: Optional[str] = None
) -> Dict[str, Any]:
    """Apply configuration overrides to a config dictionary.
    
    This is a convenience function that delegates to the override manager.
    
    Args:
        config: Original configuration dictionary
        project_id: Project identifier
        agent_id: Agent identifier
        
    Returns:
        Configuration with overrides applied
    """
    return get_override_manager().apply_overrides(config, project_id, agent_id)