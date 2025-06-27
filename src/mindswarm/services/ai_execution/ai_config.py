from typing import Any, Optional
"""
Module: mindswarm/services/ai_execution/ai_config.py
Purpose: Configuration management and settings for AI execution

This module provides the AIConfig class which handles AI provider
configuration and reasoning settings for the MindSwarm system.

Key Components:
- AIConfig: Configuration for AI loops and providers

Usage:
    aiconfig = AIConfig(
        api_key="key",
        model_id="claude-3-5-sonnet-20241022",
        provider="openrouter"
    )

Related:
- ai_loop.py - Uses this config for AI execution
- ai_providers/ - Provider implementations
"""


class AIConfig:
    """
    Configuration for the AILoop.
    
    Attributes:
        provider: AI service provider (e.g., "openrouter", "claude_max")
        api_key: API key for the provider
        model_id: Model identifier
        temperature: Generation temperature
        max_tokens: Maximum tokens to generate
        max_reasoning_tokens: Maximum reasoning tokens (0 = exclude reasoning)
        reasoning_strategy: Strategy for reasoning ("auto", "force", "disable") 
        store_reasoning: Whether to store reasoning traces for analysis
        reasoning_format: Format preference for reasoning output
        provider_settings: Provider-specific settings
    """
    def __init__(
        self,
        api_key: str,
        model_id: str,
        provider: str = "openrouter",
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        max_reasoning_tokens: Optional[int] = None,
        reasoning_strategy: str = "auto",
        store_reasoning: bool = True,
        reasoning_format: str = "text",
        provider_settings: Optional[dict[str, Any]] = None,
        **kwargs: Any
    ):
        self.provider = provider
        self.api_key = api_key
        self.model_id = model_id
        self.temperature = temperature
        self.max_tokens = max_tokens
        
        # Reasoning configuration
        self.max_reasoning_tokens = max_reasoning_tokens  # 0 = exclude reasoning entirely
        self.reasoning_strategy = reasoning_strategy  # "auto", "force", "disable"
        self.store_reasoning = store_reasoning  # Store traces for analysis
        self.reasoning_format = reasoning_format  # "text", "structured"
        
        self.provider_settings = provider_settings or {}
        
        # Store any additional keyword arguments
        for key, value in kwargs.items():
            setattr(self, key, value)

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
        config = {}
        
        if self.max_reasoning_tokens is not None:
            if self.max_reasoning_tokens == 0:
                config["reasoning"] = {"exclude": True}
            else:
                config["reasoning"] = {"max_reasoning_tokens": self.max_reasoning_tokens}
        
        return config

    def __repr__(self) -> str:
        return f"AIConfig(provider='{self.provider}', model_id='{self.model_id}', reasoning='{self.reasoning_strategy}', ...)"