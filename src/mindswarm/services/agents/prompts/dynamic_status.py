"""
Dynamic status bar generator for agent system prompts.
Provides real-time information that agents can access during operation.
"""

from datetime import datetime
from typing import Optional, Dict, Any
import logging
from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


class DynamicStatusBar:
    """
    Generates dynamic status information for agents.
    This is included as a separate system prompt for models that support it,
    or merged into the main system prompt for others.
    """
    
    @staticmethod
    def generate(
        agent_id: str,
        unread_messages: int = 0,
        current_state: Optional[str] = None,
        custom_info: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Generate a status bar prompt with current information.
        
        Args:
            agent_id: The agent's identifier (not included in output)
            unread_messages: Number of unread messages in mailbox
            current_state: Current agent state (not included in output)
            custom_info: Additional custom information to include
            
        Returns:
            Formatted status bar prompt
        """
        # Get current timestamp
        now = datetime.now()
        timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
        
        # Build status lines
        status_lines = [
            "=== CURRENT STATUS ===",
            f"Time: {timestamp}"
        ]
        
        # Add unread messages if any
        if unread_messages > 0:
            status_lines.append(f"Unread Messages: {unread_messages} 📧")
        else:
            status_lines.append("Unread Messages: None")
        
        # Add custom information if provided
        if custom_info:
            status_lines.append("---")
            for key, value in custom_info.items():
                status_lines.append(f"{key}: {value}")
        
        status_lines.append("===================")
        
        return "\n".join(status_lines)
    
    @staticmethod
    def generate_minimal(
        unread_messages: int = 0,
        current_time: Optional[datetime] = None
    ) -> str:
        """
        Generate a minimal status bar for agents with limited context.
        
        Args:
            unread_messages: Number of unread messages
            current_time: Optional specific time to use
            
        Returns:
            Minimal formatted status
        """
        if current_time is None:
            current_time = datetime.now()
        
        time_str = current_time.strftime("%H:%M")
        
        if unread_messages > 0:
            return f"[{time_str}] {unread_messages} unread message{'s' if unread_messages > 1 else ''}"
        else:
            return f"[{time_str}] No unread messages"