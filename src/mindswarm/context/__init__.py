"""Context tracking for agent file awareness and conversation history."""

from .provider import ContextProvider
from .agent_context import AgentContext
from .file_context_manager import AgentContextManager
from .conversation_manager import ContextManager
from .context_item import ContextItem
from .unified_context import UnifiedContext, Permission, ResourceLimits, TrackedFile, Message
from .unified_provider import UnifiedContextProvider

__all__ = [
    "ContextProvider",
    "AgentContext", 
    "AgentContextManager",
    "ContextManager",
    "ContextItem",
    "UnifiedContext",
    "UnifiedContextProvider",
    "Permission",
    "ResourceLimits",
    "TrackedFile",
    "Message"
]