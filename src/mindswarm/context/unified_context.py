"""
Unified Context Management System

A single, composable context system that replaces the fragmented context management
across agents, files, tools, and users. Designed for the agent-first architecture
where everything flows through mail and agents manage themselves.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional, Callable, Set, TypedDict
from datetime import datetime, timezone
from enum import Enum
import uuid

from ..services.service_registry import ServiceRegistry
from .policies import ContextPolicy


class Message(TypedDict, total=False):
    """Message format for conversation history."""
    role: str  # 'system', 'user', 'assistant', 'tool'
    content: str
    id: Optional[str]
    metadata: Optional[Dict[str, Any]]


class Permission(str, Enum):
    """Permissions that can be granted to contexts."""
    READ_WORKSPACE = "read_workspace"
    WRITE_WORKSPACE = "write_workspace"
    CREATE_AGENT = "create_agent"
    SEND_MAIL = "send_mail"
    EXECUTE_CODE = "execute_code"
    ACCESS_WEB = "access_web"
    MANAGE_PROJECT = "manage_project"


@dataclass
class ResourceLimits:
    """Resource limits for context execution."""
    max_file_size: int = 10 * 1024 * 1024  # 10MB
    max_execution_time: int = 300  # 5 minutes
    max_memory: int = 512 * 1024 * 1024  # 512MB
    max_files_open: int = 100


@dataclass
class TrackedFile:
    """A file being tracked in the context."""
    path: str
    content_hash: str
    last_modified: datetime
    size: int
    references: List[str] = field(default_factory=list)  # Message IDs that reference this file


@dataclass
class UnifiedContext:
    """
    Unified context that combines all context management needs.
    
    This replaces:
    - AgentContext (conversation history)
    - AgentContextManager (file tracking)
    - ToolContext (tool execution context)
    - Hierarchical Context (permissions/limits)
    - UserContext (user state)
    - ConversationManager (message storage)
    """
    
    # Identity
    agent_id: str
    project_id: str
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    
    # Messages (replaces AgentContext + ConversationManager)
    messages: List[Message] = field(default_factory=list)
    
    # Dynamic content providers (replaces dynamic prompts)
    dynamic_providers: Dict[str, Callable[[], str]] = field(default_factory=dict)
    
    # File tracking (replaces AgentContextManager)
    tracked_files: Dict[str, TrackedFile] = field(default_factory=dict)
    
    # Metadata (replaces UserContext and custom data)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Permissions and limits (replaces hierarchical context)
    permissions: Set[Permission] = field(default_factory=set)
    resource_limits: ResourceLimits = field(default_factory=ResourceLimits)
    
    # Service access (replaces service injection)
    services: Optional[ServiceRegistry] = None
    
    def add_message(self, message: Message) -> None:
        """Add a message to the context."""
        # Ensure message has an ID
        if 'id' not in message:
            message['id'] = str(uuid.uuid4())
        
        self.messages.append(message)
        
        # Process @ references in the message
        self._process_file_references(message)
        
        # Update activity timestamp
        self.update_activity()
    
    def get_messages(self, include_dynamic: bool = True) -> List[Message]:
        """
        Get all messages, optionally including dynamic content.
        
        For models that support multiple system messages (like OpenAI),
        dynamic content is added as separate system messages.
        For others, it's merged into the main system prompt.
        """
        messages = self.messages.copy()
        
        if include_dynamic and self.dynamic_providers:
            # Get dynamic content
            dynamic_content = []
            for name, provider in self.dynamic_providers.items():
                try:
                    content = provider()
                    if content:
                        dynamic_content.append(f"# {name}\n{content}")
                except Exception as e:
                    # Log error but don't fail
                    pass
            
            if dynamic_content:
                # Add as a system message (model-specific handling needed)
                dynamic_message: Message = {
                    "role": "system",
                    "content": "\n\n".join(dynamic_content),
                    "metadata": {"dynamic": True}
                }
                messages.append(dynamic_message)
        
        return messages
    
    def register_dynamic_provider(self, name: str, provider: Callable[[], str]) -> None:
        """Register a dynamic content provider."""
        self.dynamic_providers[name] = provider
    
    def track_file(self, path: str, content_hash: str, size: int) -> None:
        """Track a file in the context."""
        self.tracked_files[path] = TrackedFile(
            path=path,
            content_hash=content_hash,
            last_modified=datetime.now(),
            size=size
        )
    
    def is_file_stale(self, path: str, current_hash: str) -> bool:
        """Check if a tracked file has changed."""
        if path not in self.tracked_files:
            return True
        return self.tracked_files[path].content_hash != current_hash
    
    def has_permission(self, permission: Permission) -> bool:
        """Check if the context has a specific permission."""
        return permission in self.permissions
    
    def get_metadata(self, key: str, default: Any = None) -> Any:
        """Get metadata value."""
        return self.metadata.get(key, default)
    
    def set_metadata(self, key: str, value: Any) -> None:
        """Set metadata value."""
        self.metadata[key] = value
    
    def _process_file_references(self, message: Message) -> None:
        """Process @ references in a message."""
        # Simple pattern matching for @filename references
        import re
        pattern = r'@([^\s]+)'
        matches = re.findall(pattern, message.get('content', ''))
        
        for match in matches:
            # Extract file path (handle :line notation)
            file_path = match.split(':')[0]
            if file_path in self.tracked_files:
                self.tracked_files[file_path].references.append(message.get('id', ''))
    
    def to_tool_context(self) -> Dict[str, Any]:
        """
        Convert to dictionary format for backward compatibility with tools.
        This allows gradual migration from old ToolContext.
        """
        return {
            "agent_id": self.agent_id,
            "project_id": self.project_id,
            "user_id": self.user_id,
            "session_id": self.session_id,
            "workspace_path": self.metadata.get("workspace_path"),
            "current_project": self.project_id,
            "permissions": list(self.permissions),
            "services": self.services
        }
    
    def clear_messages(self) -> None:
        """Clear all messages from the context."""
        self.messages.clear()
    
    def clear_tracked_files(self) -> None:
        """Clear all tracked files."""
        self.tracked_files.clear()
    
    def reset_conversation(self, preserve_system: bool = True) -> None:
        """Reset conversation while optionally preserving system messages.
        
        Args:
            preserve_system: If True, keep system messages
        """
        if preserve_system:
            # Keep only system messages
            self.messages = [m for m in self.messages if m.get('role') == 'system']
        else:
            self.messages.clear()
        
        # Clear tracked files as they may be stale
        self.tracked_files.clear()
        
        # Update metadata
        self.set_metadata("last_reset", datetime.now(timezone.utc))
        self.set_metadata("reset_count", self.get_metadata("reset_count", 0) + 1)
    
    def should_reset(self, policy: ContextPolicy) -> bool:
        """Check if context should be reset based on policy.
        
        Args:
            policy: The context policy to check against
            
        Returns:
            True if context should be reset
        """
        now = datetime.now(timezone.utc)
        
        # Check max age
        if policy.max_age:
            created_at = self.get_metadata("created_at")
            if created_at:
                # Convert to datetime if it's a string
                if isinstance(created_at, str):
                    created_at = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                if now - created_at > policy.max_age:
                    return True
        
        # Check message count (exclude system messages if preserving them)
        if policy.max_messages:
            non_system_messages = [m for m in self.messages if m.get('role') != 'system']
            if len(non_system_messages) > policy.max_messages:
                return True
        
        # Check idle time
        if policy.reset_on_idle:
            last_activity = self.get_metadata("last_activity")
            if last_activity:
                # Convert to datetime if it's a string
                if isinstance(last_activity, str):
                    last_activity = datetime.fromisoformat(last_activity.replace('Z', '+00:00'))
                if now - last_activity > policy.reset_on_idle:
                    return True
        
        return False
    
    def update_activity(self) -> None:
        """Update the last activity timestamp."""
        self.set_metadata("last_activity", datetime.now(timezone.utc))