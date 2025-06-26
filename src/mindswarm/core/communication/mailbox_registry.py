"""
Mailbox Registry - Tracks valid mailboxes for delivery validation.

This registry ensures mail can only be sent to registered mailboxes,
preventing lost messages to non-existent agents.
"""

from typing import Dict, Optional, Set, Any
from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
from mindswarm.core.structured_logging import get_logger

logger = get_logger(__name__)


@dataclass
class MailboxInfo:
    """Information about a registered mailbox."""
    email_address: str
    agent_id: str
    project_id: str
    registered_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = field(default_factory=dict)


class MailboxRegistry:
    """Registry for tracking valid mailboxes in the system.
    
    This registry is the source of truth for which email addresses
    can receive mail. It prevents messages being sent to non-existent
    agents by validating recipients before delivery.
    """
    
    def __init__(self):
        """Initialize the mailbox registry."""
        # Map email address to mailbox info
        self._mailboxes: Dict[str, MailboxInfo] = {}
        # Index by agent_id for faster lookups
        self._by_agent_id: Dict[str, str] = {}
        # Index by project for listing project mailboxes
        self._by_project: Dict[str, Set[str]] = {}
        
    def register_mailbox(self, email_address: str, agent_id: str, project_id: str, 
                        metadata: Optional[Dict[str, Any]] = None) -> None:
        """Register a new mailbox.
        
        Args:
            email_address: Full email address (e.g., agent-123@project.local.mindswarm.ltngt.ai)
            agent_id: Agent identifier
            project_id: Project identifier
            metadata: Optional metadata about the mailbox
        """
        if email_address in self._mailboxes:
            logger.warning(f"Mailbox already registered: {email_address}")
            return
            
        info = MailboxInfo(
            email_address=email_address,
            agent_id=agent_id,
            project_id=project_id,
            metadata=metadata or {}
        )
        
        # Update all indexes
        self._mailboxes[email_address] = info
        self._by_agent_id[agent_id] = email_address
        
        if project_id not in self._by_project:
            self._by_project[project_id] = set()
        self._by_project[project_id].add(email_address)
        
        logger.info(f"Registered mailbox: {email_address} for agent {agent_id} in project {project_id}")
        
    def unregister_mailbox(self, email_address: str) -> bool:
        """Remove a mailbox registration.
        
        Args:
            email_address: Email address to unregister
            
        Returns:
            True if mailbox was unregistered, False if not found
        """
        if email_address not in self._mailboxes:
            logger.warning(f"Attempted to unregister non-existent mailbox: {email_address}")
            return False
            
        info = self._mailboxes[email_address]
        
        # Remove from all indexes
        del self._mailboxes[email_address]
        del self._by_agent_id[info.agent_id]
        self._by_project[info.project_id].discard(email_address)
        
        # Clean up empty project sets
        if not self._by_project[info.project_id]:
            del self._by_project[info.project_id]
            
        logger.info(f"Unregistered mailbox: {email_address}")
        return True
        
    def is_registered(self, email_address: str) -> bool:
        """Check if a mailbox is registered.
        
        Args:
            email_address: Email address to check
            
        Returns:
            True if registered, False otherwise
        """
        return email_address in self._mailboxes
        
    def get_mailbox_info(self, email_address: str) -> Optional[MailboxInfo]:
        """Get information about a registered mailbox.
        
        Args:
            email_address: Email address to look up
            
        Returns:
            MailboxInfo if found, None otherwise
        """
        return self._mailboxes.get(email_address)
        
    def get_agent_email(self, agent_id: str) -> Optional[str]:
        """Get email address for an agent ID.
        
        Args:
            agent_id: Agent identifier
            
        Returns:
            Email address if found, None otherwise
        """
        return self._by_agent_id.get(agent_id)
        
    def list_project_mailboxes(self, project_id: str) -> Set[str]:
        """List all mailboxes in a project.
        
        Args:
            project_id: Project identifier
            
        Returns:
            Set of email addresses in the project
        """
        return self._by_project.get(project_id, set()).copy()
        
    def list_all_mailboxes(self) -> Dict[str, MailboxInfo]:
        """Get all registered mailboxes.
        
        Returns:
            Dictionary of email address to MailboxInfo
        """
        return self._mailboxes.copy()
        
    def clear(self) -> None:
        """Clear all registrations (mainly for testing)."""
        self._mailboxes.clear()
        self._by_agent_id.clear()
        self._by_project.clear()
        logger.info("Cleared all mailbox registrations")