"""MCP integration mixin for MindSwarm agents.

This mixin allows agents to expose their tools via MCP, enabling external
AI systems to discover and use agent capabilities.
"""

import asyncio
from typing import Optional, List, Dict, Any, TYPE_CHECKING
from pathlib import Path

from mindswarm.core.logging import get_logger
from mindswarm.integrations.mcp import create_mcp_server, MindSwarmMCPTransportServer
from mindswarm.integrations.mcp.server.config import MCPServerConfig, TransportType

if TYPE_CHECKING:
    from .agent import Agent
    from mindswarm.tools.base_tool import BaseTool

logger = get_logger(__name__)


class MCPAgentMixin:
    """Mixin to add MCP server capabilities to agents.
    
    This allows agents to expose their tools via MCP, enabling external
    AI systems to interact with the agent's capabilities.
    """
    
    def __init__(self, *args, **kwargs):
        """Initialize MCP support."""
        super().__init__(*args, **kwargs)
        self._mcp_server: Optional[MindSwarmMCPTransportServer] = None
        self._mcp_enabled = False
        self._mcp_config: Optional[Dict[str, Any]] = None
    
    async def enable_mcp(self, config: Optional[Dict[str, Any]] = None) -> bool:
        """Enable MCP server for this agent.
        
        Args:
            config: Optional MCP configuration override
            
        Returns:
            True if MCP was enabled successfully
        """
        if self._mcp_enabled:
            logger.warning(f"MCP already enabled for agent {self.agent_id}")
            return True
        
        try:
            # Get agent info for tool configuration
            agent_info = getattr(self, 'agent_registry_info', None)
            if not agent_info:
                logger.error(f"No agent registry info for {self.agent_id}")
                return False
            
            # Build MCP config
            mcp_config = config or {}
            mcp_config.setdefault("server_name", f"mindswarm-{self.agent_id}")
            mcp_config.setdefault("transport", "stdio")
            mcp_config.setdefault("port", 8100 + hash(self.agent_id) % 100)
            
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
            
            logger.info(f"MCP enabled for agent {self.agent_id} on {mcp_config['transport']} transport")
            return True
            
        except Exception as e:
            logger.error(f"Failed to enable MCP for agent {self.agent_id}: {e}")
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
        logger.info(f"MCP disabled for agent {self.agent_id}")
    
    def get_mcp_status(self) -> Dict[str, Any]:
        """Get MCP server status for this agent."""
        if not self._mcp_enabled:
            return {
                "enabled": False,
                "message": "MCP not enabled for this agent"
            }
        
        return {
            "enabled": True,
            "config": self._mcp_config,
            "server_name": self._mcp_config.get("server_name"),
            "transport": self._mcp_config.get("transport"),
            "port": self._mcp_config.get("port") if self._mcp_config.get("transport") != "stdio" else None
        }
    
    async def handle_mcp_tool_execution(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        """Handle tool execution from MCP in agent context.
        
        This method ensures tools executed via MCP have proper agent context.
        
        Args:
            tool_name: Name of the tool to execute
            arguments: Tool arguments
            
        Returns:
            Tool execution result
        """
        # Ensure we have agent context for the tool
        if hasattr(self, 'context'):
            # Add agent context to arguments if not present
            if 'agent_id' not in arguments:
                arguments['agent_id'] = self.agent_id
            if 'project_id' not in arguments and hasattr(self.context, 'project_id'):
                arguments['project_id'] = self.context.project_id
        
        # Log the execution
        logger.info(f"Agent {self.agent_id} executing MCP tool: {tool_name}")
        
        # The actual execution is handled by the MCP server's tool registry
        # This method is for adding agent-specific context
        
        return arguments  # Modified arguments with context


class MCPEnabledAgent:
    """Base class for agents with MCP support.
    
    This is a convenience class that combines Agent with MCPAgentMixin.
    """
    pass  # Will be defined when we have the Agent class structure