"""
Context Size Management with Token-Aware Tracking

Provides token-based context size tracking, warnings, and management
that integrates with the existing context policy system and model registry.
"""

from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timezone
import json

from ..core.logging import get_logger
from ..model_registry import get_model_registry
from .unified_context import UnifiedContext, Message

logger = get_logger(__name__)


@dataclass
class ContextSizeInfo:
    """Information about context size and token usage."""
    message_count: int
    character_count: int
    estimated_tokens: int
    model_context_limit: Optional[int]
    usage_percentage: Optional[float]
    is_approaching_limit: bool
    is_over_limit: bool
    warning_threshold: float = 0.8  # Warn at 80% of limit
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "message_count": self.message_count,
            "character_count": self.character_count,
            "estimated_tokens": self.estimated_tokens,
            "model_context_limit": self.model_context_limit,
            "usage_percentage": self.usage_percentage,
            "is_approaching_limit": self.is_approaching_limit,
            "is_over_limit": self.is_over_limit,
            "warning_threshold": self.warning_threshold
        }


class ContextSizeManager:
    """
    Manages context size with token-aware tracking and model-specific limits.
    
    Integrates with existing context management system to provide:
    - Token-based size estimation
    - Model-specific context limits from registry
    - Early warnings before hitting limits
    - Context size optimization recommendations
    """
    
    def __init__(self):
        """Initialize the context size manager."""
        self._model_registry = None
        
    def get_context_size_info(self, context: UnifiedContext, model_id: str, 
                            provider: str = "openrouter") -> ContextSizeInfo:
        """
        Get comprehensive context size information.
        
        Args:
            context: The unified context to analyze
            model_id: The model being used
            provider: The provider for the model
            
        Returns:
            ContextSizeInfo with size analysis
        """
        # Get messages from context
        messages = context.get_messages(include_dynamic=True)
        
        # Calculate basic metrics
        message_count = len(messages)
        character_count = self._calculate_character_count(messages)
        
        # Estimate token count using a simple heuristic
        # TODO: Could be enhanced with actual tokenizer in the future
        estimated_tokens = self._estimate_token_count(messages)
        
        # Get model context limit from registry
        model_limit = self._get_model_context_limit(model_id, provider)
        
        # Calculate usage percentage and warnings
        usage_percentage = None
        is_approaching_limit = False
        is_over_limit = False
        
        if model_limit:
            usage_percentage = (estimated_tokens / model_limit) * 100
            is_approaching_limit = usage_percentage >= 80.0  # 80% threshold
            is_over_limit = estimated_tokens > model_limit
        
        return ContextSizeInfo(
            message_count=message_count,
            character_count=character_count,
            estimated_tokens=estimated_tokens,
            model_context_limit=model_limit,
            usage_percentage=usage_percentage,
            is_approaching_limit=is_approaching_limit,
            is_over_limit=is_over_limit
        )
    
    def _calculate_character_count(self, messages: List[Message]) -> int:
        """Calculate total character count in messages."""
        total_chars = 0
        for msg in messages:
            content = msg.get("content", "")
            role = msg.get("role", "")
            total_chars += len(content) + len(role)
        return total_chars
    
    def _estimate_token_count(self, messages: List[Message]) -> int:
        """
        Estimate token count using a simple heuristic.
        
        This uses the common approximation of ~4 characters per token
        for English text, which is reasonably accurate for most models.
        
        Args:
            messages: List of messages to analyze
            
        Returns:
            Estimated token count
        """
        total_chars = self._calculate_character_count(messages)
        
        # Add overhead for message structure (role, metadata, etc.)
        # Each message has some JSON structure overhead
        structure_overhead = len(messages) * 20  # ~20 chars per message structure
        
        # Use 4 characters per token as approximation
        estimated_tokens = (total_chars + structure_overhead) // 4
        
        # Add some buffer for special tokens, formatting, etc.
        estimated_tokens = int(estimated_tokens * 1.1)  # 10% buffer
        
        return estimated_tokens
    
    def _get_model_context_limit(self, model_id: str, provider: str) -> Optional[int]:
        """
        Get the context limit for a specific model from the registry.
        
        Args:
            model_id: The model identifier
            provider: The provider name
            
        Returns:
            Context limit in tokens, or None if not available
        """
        try:
            if self._model_registry is None:
                self._model_registry = get_model_registry()
            
            model_info = self._model_registry.get_model_info(model_id, provider)
            if model_info:
                return model_info.context_length
        except Exception as e:
            logger.debug(f"Could not get context limit for {model_id}: {e}")
        
        return None
    
    def check_context_before_request(self, context: UnifiedContext, model_id: str, 
                                   provider: str = "openrouter") -> Tuple[bool, str]:
        """
        Check if context is suitable for an API request.
        
        Args:
            context: The context to check
            model_id: The model that will be used
            provider: The provider
            
        Returns:
            Tuple of (is_ok, warning_message)
        """
        size_info = self.get_context_size_info(context, model_id, provider)
        
        if size_info.is_over_limit:
            return False, (
                f"Context size ({size_info.estimated_tokens} tokens) exceeds "
                f"model limit ({size_info.model_context_limit} tokens). "
                f"Context management is required."
            )
        
        if size_info.is_approaching_limit:
            return True, (
                f"Context size ({size_info.estimated_tokens} tokens) is approaching "
                f"model limit ({size_info.model_context_limit} tokens) at "
                f"{size_info.usage_percentage:.1f}%. Consider context management soon."
            )
        
        return True, ""
    
    def get_context_recommendations(self, context: UnifiedContext, model_id: str,
                                  provider: str = "openrouter") -> List[str]:
        """
        Get recommendations for context management.
        
        Args:
            context: The context to analyze
            model_id: The model being used
            provider: The provider
            
        Returns:
            List of recommendation strings
        """
        size_info = self.get_context_size_info(context, model_id, provider)
        recommendations = []
        
        if size_info.is_over_limit:
            recommendations.append("URGENT: Context exceeds model limit - immediate action required")
            recommendations.append("Use context compaction or reset to reduce size")
        elif size_info.is_approaching_limit:
            recommendations.append("Context is approaching model limit")
            recommendations.append("Consider proactive context management")
        
        # Message count recommendations
        if size_info.message_count > 100:
            recommendations.append(f"High message count ({size_info.message_count}) - consider compaction")
        
        # Character count recommendations  
        if size_info.character_count > 50000:
            recommendations.append("Large character count - review for verbose messages")
        
        if not recommendations:
            recommendations.append("Context size is healthy - no action needed")
        
        return recommendations
    
    def estimate_tokens_for_text(self, text: str) -> int:
        """
        Estimate token count for a text string.
        
        Args:
            text: The text to analyze
            
        Returns:
            Estimated token count
        """
        # Simple heuristic: ~4 characters per token
        return max(1, len(text) // 4)
    
    def get_size_summary(self, context: UnifiedContext, model_id: str,
                        provider: str = "openrouter") -> Dict[str, Any]:
        """
        Get a comprehensive size summary for reporting.
        
        Args:
            context: The context to analyze
            model_id: The model being used
            provider: The provider
            
        Returns:
            Dictionary with size summary
        """
        size_info = self.get_context_size_info(context, model_id, provider)
        recommendations = self.get_context_recommendations(context, model_id, provider)
        
        return {
            "size_info": size_info.to_dict(),
            "recommendations": recommendations,
            "model_info": {
                "model_id": model_id,
                "provider": provider,
                "context_limit": size_info.model_context_limit
            },
            "timestamp": datetime.now(timezone.utc).isoformat()
        }


# Global instance
_context_size_manager: Optional[ContextSizeManager] = None


def get_context_size_manager() -> ContextSizeManager:
    """Get the global context size manager instance."""
    global _context_size_manager
    if _context_size_manager is None:
        _context_size_manager = ContextSizeManager()
    return _context_size_manager