"""
Agent Enhancement System for Runtime Extensions.

Provides a clean interface for runtime modules to enhance core agent functionality
without creating cyclic dependencies between core and runtime.
"""

from abc import ABC, abstractmethod
from typing import Any


class AgentEnhancement(ABC):
    """Base class for agent enhancements that can be provided by runtime.

    This allows runtime to enhance agent functionality without core knowing
    about specific runtime implementations. Core provides the interface,
    runtime provides the implementation.
    """

    def __init__(self, agent_type: str):
        """Initialize enhancement for specific agent type.

        Args:
            agent_type: The type of agent this enhancement is for
        """
        self.agent_type = agent_type

    @abstractmethod
    def enhance_mail_message(self, mail: dict[str, Any]) -> dict[str, Any]:
        """Enhance a mail message with additional analysis or context.

        Args:
            mail: The mail message dictionary

        Returns:
            Enhanced mail message with additional fields
        """
        pass

    def enhance_wake_prompt(
        self, messages: list[dict[str, Any]], base_prompt: str
    ) -> str:
        """Enhance the wake prompt based on analyzed messages.

        Args:
            messages: List of enhanced mail messages
            base_prompt: The base wake prompt from core

        Returns:
            Enhanced wake prompt
        """
        # Default implementation returns base prompt unchanged
        return base_prompt
