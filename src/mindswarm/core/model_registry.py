"""
Dynamic Model Registry for AI Providers

This module provides runtime model capability discovery from AI providers,
extending the static definitions in model_capabilities.py with live data.
"""

import time
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from mindswarm.core.structured_logging import get_logger
from mindswarm.model_capabilities import MODEL_CAPABILITIES, get_model_capabilities

logger = get_logger(__name__)


class ModelInfo:
    """Extended model information from providers"""
    def __init__(self, model_id: str, provider_data: Dict[str, Any]):
        self.model_id = model_id
        self.name = provider_data.get("name", model_id)
        self.description = provider_data.get("description", "")
        
        # Context and limits
        self.context_length = provider_data.get("context_length", 4096)
        self.max_completion_tokens = provider_data.get("max_completion_tokens")
        
        # Pricing info - OpenRouter returns per-token, we store per-1M tokens
        pricing = provider_data.get("pricing", {})
        
        # Convert from per-token to per-1M tokens
        self.prompt_price = self._extract_price(pricing.get("prompt", 0.0)) * 1_000_000
        self.completion_price = self._extract_price(pricing.get("completion", 0.0)) * 1_000_000
        self.image_price = self._extract_price(pricing.get("image", 0.0)) * 1_000_000
        
        # Features
        self.supports_functions = provider_data.get("supports_functions", False)
        self.supports_parallel_functions = provider_data.get("supports_parallel_functions", False)
        self.supports_vision = provider_data.get("supports_vision", False)
        
        # Enhanced reasoning detection
        self.supports_reasoning = self._detect_reasoning_support(provider_data)
        self.reasoning_type = self._get_reasoning_type(provider_data)
        self.max_reasoning_length = provider_data.get("max_reasoning_length")
        
        # Metadata
        self.created_at = provider_data.get("created", datetime.now().isoformat())
        self.last_updated = datetime.now()
        
        # Store raw data for provider-specific fields
        self.raw_data = provider_data
    
    def _extract_price(self, price_value: Any) -> float:
        """
        Extract a float price from various formats.
        
        OpenRouter sometimes returns prices as arrays where the first element
        is the actual price. This handles that case.
        
        Args:
            price_value: The price value (float, string, or array)
            
        Returns:
            Float price value
        """
        if isinstance(price_value, (int, float)):
            return float(price_value)
        elif isinstance(price_value, str):
            try:
                return float(price_value)
            except ValueError:
                return 0.0
        elif isinstance(price_value, list) and len(price_value) > 0:
            # OpenRouter sometimes returns prices as arrays
            # Take the first element if it's a valid number
            return self._extract_price(price_value[0])
        else:
            return 0.0
    
    def _detect_reasoning_support(self, provider_data: Dict[str, Any]) -> bool:
        """
        Intelligently detect if a model supports reasoning/thinking.
        
        Uses multiple heuristics:
        1. Explicit "reasoning" in supported_parameters
        2. Model name patterns (o1, reasoning, think)
        3. Description mentions reasoning/thinking/chain-of-thought
        4. Provider-specific reasoning fields
        """
        # Check supported parameters
        supported_params = provider_data.get("supported_parameters", [])
        if "reasoning" in supported_params:
            return True
        
        # Check model ID for reasoning patterns
        model_id = provider_data.get("id", "").lower()
        reasoning_patterns = ["o1", "reasoning", "think", "magistral"]
        if any(pattern in model_id for pattern in reasoning_patterns):
            return True
        
        # Check description for reasoning keywords
        description = provider_data.get("description", "").lower()
        reasoning_keywords = [
            "reasoning", "thinking", "chain-of-thought", "cot", 
            "step-by-step", "problem-solving", "analytical"
        ]
        if any(keyword in description for keyword in reasoning_keywords):
            return True
        
        # Provider-specific checks
        if provider_data.get("supports_reasoning"):
            return True
        
        return False
    
    def _get_reasoning_type(self, provider_data: Dict[str, Any]) -> Optional[str]:
        """
        Determine the type of reasoning support.
        
        Returns:
            - "exposed": Reasoning tokens are exposed to users
            - "hidden": Model has reasoning but tokens not exposed  
            - "chain-of-thought": Supports chain-of-thought prompting
            - None: No reasoning support
        """
        if not self.supports_reasoning:
            return None
        
        # First check if provider explicitly specifies reasoning type
        provider_reasoning_type = provider_data.get("reasoning_type")
        if provider_reasoning_type in ["exposed", "hidden", "chain-of-thought"]:
            return provider_reasoning_type
        
        model_id = provider_data.get("id", "").lower()
        
        # OpenAI o1 models expose reasoning
        if "o1" in model_id:
            return "exposed"
        
        # Models with reasoning parameter typically expose it
        supported_params = provider_data.get("supported_parameters", [])
        if "reasoning" in supported_params:
            return "exposed"
        
        # Other models likely use chain-of-thought
        return "chain-of-thought"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "model_id": self.model_id,
            "name": self.name,
            "description": self.description,
            "context_length": self.context_length,
            "max_completion_tokens": self.max_completion_tokens,
            "pricing": {
                "prompt": self.prompt_price,
                "completion": self.completion_price,
                "image": self.image_price,
            },
            "supports_functions": self.supports_functions,
            "supports_parallel_functions": self.supports_parallel_functions,
            "supports_vision": self.supports_vision,
            "supports_reasoning": self.supports_reasoning,
            "reasoning_type": self.reasoning_type,
            "max_reasoning_length": self.max_reasoning_length,
            "created_at": self.created_at,
            "last_updated": self.last_updated.isoformat(),
        }


class ModelRegistry:
    """
    Dynamic model registry that fetches and caches model information
    from AI providers at runtime.
    """
    
    # Cache TTL in seconds (1 hour)
    CACHE_TTL = 3600
    
    def __init__(self):
        self._cache: Dict[str, ModelInfo] = {}
        self._last_fetch: Dict[str, float] = {}
        self._providers = {}
        self._provider_models: Dict[str, List[str]] = {}  # Track which models belong to which provider
        
    def register_provider(self, provider_name: str, provider_instance: Any) -> None:
        """
        Register a provider instance that can fetch model information.
        
        Args:
            provider_name: Name of the provider (e.g., "openrouter")
            provider_instance: Instance with a list_models() method
        """
        self._providers[provider_name] = provider_instance
        logger.info(f"Registered provider for model discovery: {provider_name}")
    
    def fetch_models(self, provider_name: str, force: bool = False) -> List[ModelInfo]:
        """
        Fetch model information from a specific provider.
        
        Args:
            provider_name: Name of the provider to fetch from
            force: Force refresh even if cache is valid
            
        Returns:
            List of ModelInfo objects
        """
        # Check cache validity
        last_fetch = self._last_fetch.get(provider_name, 0)
        if not force and (time.time() - last_fetch) < self.CACHE_TTL:
            # Return cached models for this provider
            # We track which models came from which provider fetch
            return self._get_provider_models(provider_name)
        
        if provider_name not in self._providers:
            logger.warning(f"No provider registered for: {provider_name}")
            return []
        
        try:
            provider = self._providers[provider_name]
            
            # Fetch models from provider
            if hasattr(provider, 'list_models'):
                raw_models = provider.list_models()
            else:
                logger.warning(f"Provider {provider_name} doesn't support list_models")
                return []
            
            # Process and cache models
            models = []
            model_ids = []
            for model_data in raw_models:
                model_id = model_data.get("id")
                if not model_id:
                    continue
                
                # Create ModelInfo
                model_info = ModelInfo(model_id, model_data)
                models.append(model_info)
                model_ids.append(model_id)
                
                # Update cache
                self._cache[model_id] = model_info
            
            # Track which models belong to this provider
            self._provider_models[provider_name] = model_ids
            
            # Update fetch timestamp
            self._last_fetch[provider_name] = time.time()
            
            logger.info(f"Fetched {len(models)} models from {provider_name}")
            return models
            
        except Exception as e:
            logger.error(f"Failed to fetch models from {provider_name}: {e}")
            return []
    
    def _get_provider_models(self, provider_name: str) -> List[ModelInfo]:
        """Get cached models for a specific provider"""
        model_ids = self._provider_models.get(provider_name, [])
        return [self._cache[model_id] for model_id in model_ids if model_id in self._cache]
    
    def get_model_info(self, model_id: str) -> Optional[ModelInfo]:
        """
        Get information for a specific model.
        
        Args:
            model_id: Model identifier (e.g., "openai/gpt-4")
            
        Returns:
            ModelInfo object or None if not found
        """
        # Check cache first
        if model_id in self._cache:
            model_info = self._cache[model_id]
            # Check if cache is still valid
            if (time.time() - model_info.last_updated.timestamp()) < self.CACHE_TTL:
                return model_info
        
        # Try to fetch from the appropriate provider
        provider_name = self._guess_provider_from_model_id(model_id)
        if provider_name:
            self.fetch_models(provider_name)
            return self._cache.get(model_id)
        
        return None
    
    def _guess_provider_from_model_id(self, model_id: str) -> Optional[str]:
        """Guess provider from model ID format"""
        # Most OpenRouter models use provider/model format
        if "/" in model_id:
            # For now, assume OpenRouter handles all these
            return "openrouter"
        return None
    
    def get_enhanced_capabilities(self, model_id: str) -> Dict[str, Any]:
        """
        Get model capabilities enhanced with dynamic provider data.
        
        This merges static definitions from model_capabilities.py with
        dynamic data from providers.
        
        Args:
            model_id: Model identifier
            
        Returns:
            Enhanced capability dictionary
        """
        # Start with static capabilities (without registry to avoid recursion)
        static_caps = get_model_capabilities(model_id, use_registry=False)
        
        # Get dynamic info
        model_info = self.get_model_info(model_id)
        if not model_info:
            return static_caps
        
        # Merge dynamic data into capabilities
        enhanced = static_caps.copy()
        
        # Add/update with dynamic data
        enhanced["context_length"] = model_info.context_length
        enhanced["max_completion_tokens"] = model_info.max_completion_tokens
        enhanced["pricing"] = {
            "prompt": model_info.prompt_price,
            "completion": model_info.completion_price,
            "image": model_info.image_price,
        }
        
        # Update feature support based on provider data
        if model_info.supports_functions:
            enhanced["multi_tool"] = True
        if model_info.supports_parallel_functions:
            enhanced["parallel_tools"] = True
        if model_info.supports_reasoning:
            enhanced["supports_reasoning"] = True
        if model_info.supports_vision:
            enhanced["supports_vision"] = True
        
        # Add metadata
        enhanced["last_updated"] = model_info.last_updated.isoformat()
        enhanced["provider_name"] = model_info.name
        enhanced["description"] = model_info.description
        
        return enhanced
    
    def get_all_models(self, provider_name: Optional[str] = None) -> List[str]:
        """
        Get list of all known model IDs.
        
        Args:
            provider_name: Filter by provider (optional)
            
        Returns:
            List of model IDs
        """
        if provider_name:
            # Ensure we have fresh data for this provider
            self.fetch_models(provider_name)
            return self._provider_models.get(provider_name, [])
        
        # Return all cached models
        return list(self._cache.keys())


# Global registry instance
_model_registry: Optional[ModelRegistry] = None


def get_model_registry() -> ModelRegistry:
    """Get the global model registry instance"""
    global _model_registry
    if _model_registry is None:
        _model_registry = ModelRegistry()
    return _model_registry