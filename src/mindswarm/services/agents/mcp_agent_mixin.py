"""MCP integration mixin for MindSwarm agents.

This mixin allows agents to expose their tools via MCP, enabling external
AI systems to discover and use agent capabilities.
"""

from typing import TYPE_CHECKING, Any, Protocol

from mindswarm.core.logging import get_logger
from mindswarm.integrations.mcp import MindSwarmMCPTransportServer, create_mcp_server  # type: ignore[import-not-found]

if TYPE_CHECKING:

    class AgentProtocol(Protocol):
        agent_id: str
        agent_registry_info: Any


logger = get_logger(__name__)


class MCPAgentMixin:
    """Mixin to add MCP server capabilities to agents.

    This allows agents to expose their tools via MCP, enabling external
    AI systems to interact with the agent's capabilities.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Initialize MCP support."""
        super().__init__(*args, **kwargs)
        self._mcp_server: MindSwarmMCPTransportServer | None = None
        self._mcp_enabled = False
        self._mcp_config: dict[str, Any] | None = None

    async def enable_mcp(self, config: dict[str, Any] | None = None) -> bool:
        """Enable MCP server for this agent.

        Args:
            config: Optional MCP configuration override

        Returns:
            True if MCP was enabled successfully
        """
        from typing import cast

        # Type checking hint for mypy
        agent_self = cast("AgentProtocol", self) if TYPE_CHECKING else self

        if self._mcp_enabled:
            logger.warning(
                f"MCP already enabled for agent {getattr(self, 'agent_id', 'unknown')}"
            )
            return True

        try:
            # Get agent info for tool configuration
            agent_info = (
                getattr(agent_self, "agent_registry_info", None)
                if TYPE_CHECKING
                else getattr(self, "agent_registry_info", None)
            )
            agent_id = (
                getattr(agent_self, "agent_id", "unknown")
                if TYPE_CHECKING
                else getattr(self, "agent_id", "unknown")
            )
            if not agent_info:
                logger.error(f"No agent registry info for {agent_id}")
                return False

            # Build MCP config
            mcp_config = config or {}
            mcp_config.setdefault("server_name", f"mindswarm-{agent_id}")
            mcp_config.setdefault("transport", "stdio")
            mcp_config.setdefault("port", 8100 + hash(agent_id) % 100)

            # Configure tool exposure based on agent's tool configuration
            if agent_info.tool_sets:
                # Agent has specific tool sets - expose only those
                mcp_config["include_categories"] = agent_info.tool_sets

            if agent_info.allow_tools:
                mcp_config["include_tools"] = agent_info.allow_tools

            if agent_info.deny_tools:
                mcp_config["exclude_tools"] = agent_info.deny_tools

            # Create MCP server
            self._mcp_server = await create_mcp_server(mcp_config)
            self._mcp_config = mcp_config
            self._mcp_enabled = True

            logger.info(
                f"MCP enabled for agent {agent_id} on {mcp_config['transport']} transport"
            )
            return True

        except Exception as e:
            logger.error(
                f"Failed to enable MCP for agent {getattr(self, 'agent_id', 'unknown')}: {e}"
            )
            return False

    async def disable_mcp(self) -> None:
        """Disable MCP server for this agent."""
        if not self._mcp_enabled:
            return

        if self._mcp_server:
            # Server shutdown is handled by server lifecycle
            self._mcp_server = None

        self._mcp_enabled = False
        self._mcp_config = None
        logger.info(f"MCP disabled for agent {getattr(self, 'agent_id', 'unknown')}")

    def get_mcp_status(self) -> dict[str, Any]:
        """Get MCP server status for this agent."""
        if not self._mcp_enabled:
            return {"enabled": False, "message": "MCP not enabled for this agent"}

        if self._mcp_config is None:
            return {
                "enabled": True,
                "config": None,
                "error": "MCP config not available",
            }

        return {
            "enabled": True,
            "config": self._mcp_config,
            "server_name": self._mcp_config.get("server_name"),
            "transport": self._mcp_config.get("transport"),
            "port": (
                self._mcp_config.get("port")
                if self._mcp_config.get("transport") != "stdio"
                else None
            ),
        }

    async def handle_mcp_tool_execution(
        self, tool_name: str, arguments: dict[str, Any]
    ) -> Any:
        """Handle tool execution from MCP in agent context.

        This method ensures tools executed via MCP have proper agent context.

        Args:
            tool_name: Name of the tool to execute
            arguments: Tool arguments

        Returns:
            Tool execution result
        """
        # Ensure we have agent context for the tool
        if hasattr(self, "context"):
            # Add agent context to arguments if not present
            if "agent_id" not in arguments:
                arguments["agent_id"] = getattr(self, "agent_id", "unknown")
            if "project_id" not in arguments and hasattr(self.context, "project_id"):
                arguments["project_id"] = self.context.project_id

        # Log the execution
        logger.info(
            f"Agent {getattr(self, 'agent_id', 'unknown')} executing MCP tool: {tool_name}"
        )

        # The actual execution is handled by the MCP server's tool registry
        # This method is for adding agent-specific context

        return arguments  # Modified arguments with context


class MCPEnabledAgent:
    """Base class for agents with MCP support.

    This is a convenience class that combines Agent with MCPAgentMixin.
    """

    pass  # Will be defined when we have the Agent class structure
