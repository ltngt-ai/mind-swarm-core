"""AI Providers module initialization"""
from .base import AIService, AIStreamChunk
from .factory import AIProviderFactory

# Import providers to register them
from .openrouter import OpenRouterAIService
# from .claude_max import ClaudeMaxAIService  # Disabled - failed experiment

# Register default providers
AIProviderFactory.register_provider("openrouter", OpenRouterAIService)
# AIProviderFactory.register_provider("claude_max", ClaudeMaxAIService)  # Disabled

# Register Claude CLI wrapper provider (fallback) if SDK is available
try:
    from .claude_cli_wrapper import ClaudeCliWrapperAIService
    AIProviderFactory.register_provider("claude_cli", ClaudeCliWrapperAIService)
except ImportError:
    # claude-code-sdk not installed
    pass

# Register with model registry when available
def register_with_model_registry():
    """Register providers with the model registry for dynamic capability discovery"""
    try:
        from mindswarm.model_registry import get_model_registry
        registry = get_model_registry()
        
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
    # "ClaudeMaxAIService",  # Disabled - failed experiment
]

# Add ClaudeCliWrapperAIService to __all__ if available
try:
    from .claude_cli_wrapper import ClaudeCliWrapperAIService
    __all__.append("ClaudeCliWrapperAIService")
except ImportError:
    pass