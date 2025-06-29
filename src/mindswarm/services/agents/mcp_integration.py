"""MCP integration for MindSwarm agents.

This module provides integration between MindSwarm agents and MCP,
allowing agents to expose their tools and enabling external AI systems
to participate in the swarm.
"""
# mypy: ignore-errors

# TODO: MCP integration temporarily disabled during tool system refactor
# This advanced feature will be updated to work with the new tool architecture
# where tools are YAML + execute_async functions instead of BaseTool classes


from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


# Temporary stub to prevent import errors
class AgentMCPIntegration:
    """Stub for MCP integration - disabled during tool refactor."""

    def __init__(self) -> None:
        logger.warning(
            "MCP integration is temporarily disabled during tool system refactor"
        )


def get_agent_mcp_integration() -> AgentMCPIntegration:
    """Get stub MCP integration."""
    return AgentMCPIntegration()


# TEMPORARILY COMMENTED OUT - MCP integration needs update for new tool architecture
"""
from dataclasses import dataclass, field
from mindswarm.integrations.mcp import MindSwarmMCPTransportClient, connect_mcp_client
from mindswarm.tools.base_tool import BaseTool
from mindswarm.tools.tool_registry import get_tool_registry


@dataclass
class MCPToolAdapter:  # (BaseTool) - removed, needs update for new architecture
    '''Adapter to expose MCP tools as MindSwarm tools.

    This allows agents to use tools from external MCP servers.
    '''

    mcp_client: MindSwarmMCPTransportClient
    mcp_tool_name: str
    mcp_server_name: str
    mcp_description: str = ""
    mcp_parameters: dict[str, Any] = field(default_factory=dict)

    @property
    def name(self) -> str:
        '''Tool name with MCP prefix.'''
        return f"mcp_{self.mcp_server_name}_{self.mcp_tool_name}"

    @property
    def description(self) -> str:
        '''Get tool description from MCP.'''
        return (
            self.mcp_description
            or f"MCP tool '{self.mcp_tool_name}' from {self.mcp_server_name}"
        )

    @property
    def parameters_schema(self) -> dict[str, Any]:
        '''Get parameters schema.'''
        return self.mcp_parameters

    async def execute_async(self, **kwargs: Any) -> dict[str, Any]:
        '''Execute the MCP tool.'''
        try:
            result = await self.mcp_client.call_tool(self.mcp_tool_name, kwargs)

            # Wrap result in standard format
            if isinstance(result, str):
                return {"content": result}
            elif isinstance(result, dict):
                return result
            else:
                return {"content": str(result)}

        except Exception as e:
            logger.error(f"Error executing MCP tool {self.name}: {e}")
            return {"error": str(e)}


class AgentMCPIntegration:
    '''Manages MCP integration for agents.

    This class handles:
    1. Connecting agents to external MCP servers as clients
    2. Exposing agent tools via MCP servers
    3. Managing MCP tool adapters
    '''

    def __init__(self) -> None:
        '''Initialize MCP integration.'''
        self._mcp_clients: dict[str, MindSwarmMCPTransportClient] = {}
        self._mcp_tool_adapters: dict[str, MCPToolAdapter] = {}
        self._agent_mcp_permissions: dict[
            str, set[str]
        ] = {}  # agent_id -> set of allowed MCP servers

    async def connect_agent_to_mcp_server(
        self, agent_id: str, server_name: str, config: dict[str, Any]
    ) -> bool:
        '''Connect an agent to an external MCP server.

        Args:
            agent_id: ID of the agent
            server_name: Name for the MCP server connection
            config: MCP client configuration

        Returns:
            True if connection successful
        '''
        try:
            # Check if agent has permission
            if not self._check_agent_permission(agent_id, server_name):
                logger.warning(
                    f"Agent {agent_id} not authorized for MCP server {server_name}"
                )
                return False

            # Connect to MCP server
            client = await connect_mcp_client(server_name, config)
            if not client:
                return False

            # Discover and register tools
            await self._discover_and_register_tools(client, server_name, agent_id)

            logger.info(f"Agent {agent_id} connected to MCP server {server_name}")
            return True

        except Exception as e:
            logger.error(
                f"Failed to connect agent {agent_id} to MCP server {server_name}: {e}"
            )
            return False

    async def _discover_and_register_tools(
        self, client: MindSwarmMCPTransportClient, server_name: str, agent_id: str
    ) -> None:
        '''Discover tools from MCP server and register them.'''
        try:
            # List available tools
            tools = await client.list_tools()

            # Get tool registry
            tool_registry = get_tool_registry()

            # Create adapters for each tool
            for tool_def in tools:
                # Create adapter
                adapter = MCPToolAdapter(
                    mcp_client=client,
                    mcp_tool_name=tool_def.name,
                    mcp_server_name=server_name,
                )

                # Store adapter
                adapter_key = f"{server_name}:{tool_def.name}"
                self._mcp_tool_adapters[adapter_key] = adapter

                # Register with tool registry (if we have one)
                # This makes the tool available to the agent
                if tool_registry:
                    # Tool registry might need updates to support dynamic registration
                    logger.debug(
                        f"Would register MCP tool {adapter.name} with registry"
                    )

            logger.info(f"Discovered {len(tools)} tools from MCP server {server_name}")

        except Exception as e:
            logger.error(f"Failed to discover tools from {server_name}: {e}")

    def set_agent_mcp_permissions(
        self, agent_id: str, allowed_servers: list[str]
    ) -> None:
        '''Set which MCP servers an agent can connect to.

        Args:
            agent_id: ID of the agent
            allowed_servers: List of allowed MCP server names
        '''
        self._agent_mcp_permissions[agent_id] = set(allowed_servers)
        logger.info(f"Set MCP permissions for agent {agent_id}: {allowed_servers}")

    def _check_agent_permission(self, agent_id: str, server_name: str) -> bool:
        '''Check if agent has permission to use an MCP server.'''
        if agent_id not in self._agent_mcp_permissions:
            # No explicit permissions set - could default to allow or deny
            return True  # Default to allow for now

        return server_name in self._agent_mcp_permissions[agent_id]

    def get_mcp_tools_for_agent(self, agent_id: str) -> list[MCPToolAdapter]:
        '''Get all MCP tools available to an agent.'''
        tools = []

        for _, adapter in self._mcp_tool_adapters.items():
            server_name = adapter.mcp_server_name
            if self._check_agent_permission(agent_id, server_name):
                tools.append(adapter)

        return tools


# Global integration instance
_agent_mcp_integration: AgentMCPIntegration | None = None


def get_agent_mcp_integration() -> AgentMCPIntegration:
    '''Get the global agent MCP integration instance.'''
    global _agent_mcp_integration
    if _agent_mcp_integration is None:
        _agent_mcp_integration = AgentMCPIntegration()
    return _agent_mcp_integration
"""
