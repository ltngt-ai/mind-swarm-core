"""Agent State Management for AI Loop.

This module handles agent state extraction from AI responses and narrative
logging of state transitions.
"""

import re
from typing import Any

from mind_swarm.agent.ai_execution.ai_config import AgentContext
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class AgentStateManager:
    """Handles agent state extraction and management."""

    def __init__(self, agent_context: AgentContext):
        """Initialize the agent state manager.

        Args:
            agent_context: Required agent context containing project_id, agent_id, etc.
        """
        self.agent_context = agent_context

    def extract_agent_state(self, response: str) -> tuple[str, str]:
        """Extract agent state marker from response and return cleaned response.

        Looks for pattern: ~~__ AGENT_STATE: (CONTINUE|WAIT_FOR_MAIL) __~~

        Args:
            response: The AI response text

        Returns:
            Tuple of (cleaned_response, state) where state is 'CONTINUE' or 'WAIT_FOR_MAIL'
        """
        if not response:
            # Empty response (common for tool-only responses) - default to WAIT_FOR_MAIL without warning
            return response, "WAIT_FOR_MAIL"

        # Pattern to match the agent state marker (with optional whitespace)
        pattern = r"~~__\s*AGENT_STATE:\s*(CONTINUE|WAIT_FOR_MAIL)\s*__~~"
        match = re.search(pattern, response, re.IGNORECASE)

        if match:
            state = match.group(1).upper()  # Normalize to uppercase
            # Remove all markers from the response
            cleaned = re.sub(pattern, "", response, flags=re.IGNORECASE).rstrip()
            logger.debug(f"Extracted agent state: {state}")
            return cleaned, state

        # No marker found - only warn if response has substantial content
        # Short responses like "Checking..." or single words are likely from tool responses
        if len(response.strip()) > 50:  # Only warn for responses with real content
            logger.warning(
                f"⚠️ No agent state marker found in response! Response preview: {response[:100]}... Defaulting to WAIT_FOR_MAIL"
            )

            # Only log to narrative logger for substantial responses
            agent_id = self.agent_context.get("agent_id", "unknown")
            narrative_logger = self.agent_context.get("narrative_logger")
            if narrative_logger:
                narrative_logger._write_line(
                    agent_id,
                    "\n⚠️ WARNING: No agent state marker found! Defaulting to WAIT_FOR_MAIL",
                    None,  # agent_name not in AgentContext
                )
        else:
            # Short response, likely from tool processing - debug only
            logger.debug(
                f"No state marker in short response ({len(response)} chars): {response.strip()}"
            )

        return response, "WAIT_FOR_MAIL"

    def update_response_with_state(
        self, response_data: dict[str, Any], result: dict[str, Any], log_prefix: str
    ) -> None:
        """Extract agent state from response and update both response_data and result.

        Handles both tool-only responses and text responses with state markers.

        Args:
            response_data: The response data dictionary to update
            result: The result dictionary to update
            log_prefix: Prefix for logging (e.g., "AGENT STATE" or "CONTINUATION AGENT STATE")
        """
        # Check if this is a tool-only response first
        if response_data.get("tool_calls"):
            # Tool-only response - default to WAIT_FOR_MAIL without warning
            response_data["agent_state"] = "WAIT_FOR_MAIL"
            result["agent_state"] = "WAIT_FOR_MAIL"
            logger.debug(f"{log_prefix}: Tool-only response, no agent state to extract")
        elif response_data.get("response"):
            # Has text response - extract state
            cleaned_response, agent_state = self.extract_agent_state(
                response_data["response"]
            )
            response_data["response"] = cleaned_response
            response_data["agent_state"] = agent_state
            result["response"] = cleaned_response
            result["agent_state"] = agent_state
            logger.info(f"🤖 {log_prefix}: {agent_state}")

            # Log to narrative logger
            self._log_state_to_narrative(agent_state)

    def _log_state_to_narrative(self, agent_state: str) -> None:
        """Log agent state transition to narrative logger.

        Args:
            agent_state: The extracted agent state (CONTINUE or WAIT_FOR_MAIL)
        """
        agent_id = self.agent_context.get("agent_id", "unknown")

        narrative_logger = self.agent_context.get("narrative_logger")

        # Log the state decision
        if narrative_logger:
            if agent_state == "CONTINUE":
                narrative_logger._write_line(
                    agent_id, "\n🔄 Agent wants to CONTINUE processing", None
                )
            else:
                narrative_logger._write_line(
                    agent_id, "\n📬 Agent chose to WAIT_FOR_MAIL", None
                )
