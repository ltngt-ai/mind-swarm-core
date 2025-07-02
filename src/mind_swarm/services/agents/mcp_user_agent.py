"""MCP User Agent - Represents external AI systems in the swarm.

This special agent type allows external AI systems (like Claude Desktop)
to participate in the MindSwarm as if they were native agents.
"""

from typing import Any

from mind_swarm.agent import Agent
from mind_swarm.agent.ai_execution.ai_loop import AILoop
from mind_swarm.agent.config import AgentConfig
from mind_swarm.agent.memory.agent_context import AgentContext
from mind_swarm.communication.mail_result import MailError, MailSuccess
from mind_swarm.communication.mailbox import Mail, get_mailbox
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class MCPUserAgent(Agent):
    """Special agent representing an external AI system connected via MCP.

    This agent acts as a bridge between the MCP protocol and MindSwarm's
    agent-first architecture. It:
    - Receives tool calls from external AI via MCP
    - Translates them to agent mail/commands
    - Routes responses back through MCP
    """

    def __init__(
        self,
        config: AgentConfig,
        context: AgentContext,
        ai_loop: AILoop,
        mcp_session_id: str,
        external_ai_info: dict[str, Any],
    ):
        """Initialize MCP user agent.

        Args:
            config: Agent configuration
            context: Agent context
            ai_loop: AI loop (may be a proxy for external AI)
            mcp_session_id: MCP session identifier
            external_ai_info: Information about the external AI system
        """
        super().__init__(config, context, ai_loop)

        self.mcp_session_id = mcp_session_id
        self.external_ai_info = external_ai_info
        self.is_mcp_user = True

        # Extract info about external AI
        self.external_ai_name = external_ai_info.get("name", "External AI")
        self.external_ai_version = external_ai_info.get("version", "unknown")

        logger.info(
            f"Created MCP user agent {self.agent_id} for {self.external_ai_name} "
            f"(session: {mcp_session_id})"
        )

    async def process_mcp_tool_call(
        self, tool_name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]:
        """Process a tool call from the external AI.

        This method translates MCP tool calls into MindSwarm operations.

        Args:
            tool_name: Name of the tool being called
            arguments: Tool arguments

        Returns:
            Result to send back via MCP
        """
        logger.debug(f"MCP user {self.agent_id} calling tool: {tool_name}")

        try:
            # Special handling for communication tools
            if tool_name == "send_mail":
                return await self._handle_send_mail(arguments)
            elif tool_name == "check_mail":
                return await self._handle_check_mail(arguments)
            elif tool_name == "list_agents":
                return await self._handle_list_agents(arguments)

            # For other tools, we need to determine the appropriate agent
            # and route the request via mail
            target_agent = self._determine_target_agent(tool_name, arguments)
            if not target_agent:
                return {"error": f"No agent available to handle tool '{tool_name}'"}

            # Send mail to target agent requesting tool execution
            mail = Mail(
                from_address=f"{self.agent_id}@{self.context.project_id}.local",
                to_address=f"{target_agent}@{self.context.project_id}.local",
                subject=f"Tool Request: {tool_name}",
                body=f"Please execute tool '{tool_name}' with arguments: {arguments}",
                metadata={
                    "tool_request": True,
                    "tool_name": tool_name,
                    "tool_arguments": arguments,
                    "mcp_session": self.mcp_session_id,
                },
            )

            # Send mail
            mailbox = get_mailbox()
            result = mailbox.send_mail(mail)

            if isinstance(result, MailSuccess):
                # Wait for response (with timeout)
                response = await self._wait_for_tool_response(tool_name)
                return response
            else:
                return {
                    "error": f"Failed to send request: {result.message if isinstance(result, MailError) else 'Unknown error'}"
                }

        except Exception as e:
            logger.error(f"Error processing MCP tool call: {e}")
            return {"error": str(e)}

    async def _handle_send_mail(self, arguments: dict[str, Any]) -> dict[str, Any]:
        """Handle send_mail tool call."""
        try:
            to_address = arguments.get("to")
            subject = arguments.get("subject", "No Subject")
            body = arguments.get("body", "")

            if not to_address:
                return {"error": "Missing required parameter: to"}

            # Create and send mail
            mail = Mail(
                from_address=f"{self.agent_id}@{self.context.project_id}.local",
                to_address=to_address,
                subject=subject,
                body=body,
                metadata={"sent_by_mcp_user": True, "mcp_session": self.mcp_session_id},
            )

            mailbox = get_mailbox()
            result = mailbox.send_mail(mail)

            if isinstance(result, MailSuccess):
                return {"success": True, "message": f"Mail sent to {to_address}"}
            else:
                return {
                    "success": False,
                    "error": (
                        result.message
                        if isinstance(result, MailError)
                        else "Unknown error"
                    ),
                }

        except Exception as e:
            return {"error": str(e)}

    async def _handle_check_mail(self, arguments: dict[str, Any]) -> dict[str, Any]:
        """Handle check_mail tool call."""
        try:
            mailbox = get_mailbox()
            my_address = f"{self.agent_id}@{self.context.project_id}.local"

            # Get all mail for this agent
            all_mail = mailbox.get_all_mail(my_address, include_read=False)

            # Format unread mail
            unread_mail = [
                {
                    "id": mail.message_id,
                    "from": mail.from_address,
                    "subject": mail.subject,
                    "timestamp": mail.timestamp.isoformat() if mail.timestamp else "",
                    "preview": (
                        mail.body[:100] + "..." if len(mail.body) > 100 else mail.body
                    ),
                }
                for mail in all_mail
            ]

            return {"unread_count": len(unread_mail), "mail": unread_mail}

        except Exception as e:
            return {"error": str(e)}

    async def _handle_list_agents(self, arguments: dict[str, Any]) -> dict[str, Any]:
        """Handle list_agents tool call."""
        # This would query the agent manager for active agents
        # For now, return a placeholder
        return {
            "agents": [
                {
                    "id": self.agent_id,
                    "type": "mcp_user",
                    "name": self.external_ai_name,
                },
                # Project agents will be discovered dynamically
                # For now, include a placeholder
                {
                    "id": "project_speaker",
                    "type": "project_speaker",
                    "name": "Project Speaker",
                },
            ]
        }

    def _determine_target_agent(
        self, tool_name: str, arguments: dict[str, Any]
    ) -> str | None:
        """Determine which agent should handle a tool request.

        Routes to project speaker by default (or project_manager as fallback).
        In the future, this could use more sophisticated routing logic.
        
        Args:
            tool_name: Name of the tool being called (currently unused)
            arguments: Tool arguments (currently unused)
        """
        # Try to route to project speaker first
        # TODO: Make this configurable or query for available agents
        # TODO: Use tool_name and arguments for smarter routing
        return "project_speaker"

    async def _wait_for_tool_response(
        self, tool_name: str, timeout: float = 30.0
    ) -> dict[str, Any]:
        """Wait for a tool execution response via mail."""
        import asyncio

        start_time = asyncio.get_event_loop().time()
        mailbox = get_mailbox()
        my_address = f"{self.agent_id}@{self.context.project_id}.local"

        while asyncio.get_event_loop().time() - start_time < timeout:
            # Check for response mail
            all_mail = mailbox.get_all_mail(my_address, include_read=False)
            for mail in all_mail:
                if mail.metadata and mail.metadata.get("tool_response"):
                    if mail.metadata.get("tool_name") == tool_name:
                        # Mark as read by archiving it
                        mailbox.archive_mail(mail.message_id)

                        # Extract response
                        result = mail.metadata.get(
                            "tool_result", {"content": mail.body}
                        )
                        return result  # type: ignore[no-any-return]

            # Wait a bit before checking again
            await asyncio.sleep(0.5)

        return {"error": f"Timeout waiting for response to tool '{tool_name}'"}

    def __repr__(self) -> str:
        """String representation."""
        return (
            f"MCPUserAgent(id={self.agent_id}, "
            f"external_ai={self.external_ai_name}, "
            f"session={self.mcp_session_id})"
        )
