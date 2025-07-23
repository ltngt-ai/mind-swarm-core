"""AI Providers module initialization"""

from .base import AIService, AIStreamChunk
from .dspy_lm_base import MindSwarmDSPyLM
from .dspy_openrouter import OpenRouterDSPyLM
from .factory import AIProviderFactory

# Import providers to register them
from .openrouter import OpenRouterAIService

# Register default providers
AIProviderFactory.register_provider("openrouter", OpenRouterAIService)

# Register DSPy LM providers
AIProviderFactory.register_dspy_provider("openrouter", OpenRouterDSPyLM)


# Register with model registry when available
def register_with_model_registry() -> None:
    """Register providers with the model registry for dynamic capability discovery"""
    try:
        from mind_swarm.ai_models.model_registry import get_model_registry

        get_model_registry()

        # For now, we can't register a class, we need an instance
        # This will be done when providers are created
        pass
    except ImportError:
        # Model registry not available yet
        pass


__all__ = [
    "AIService",
    "AIStreamChunk",
    "AIProviderFactory",
    "OpenRouterAIService",
    "MindSwarmDSPyLM",
    "OpenRouterDSPyLM",
]
