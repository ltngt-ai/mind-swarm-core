"""
Agent Template Registry for MindSwarm.

This module provides the template/instance pattern for agents by using
the agent role as the template type. It works directly with AgentRegistry
to avoid redundancy.
"""

from typing import Dict, Optional, List, Set
from pathlib import Path
import logging

from mindswarm.core.logging import get_logger
from mindswarm.services.agents.registry import AgentInfo, AgentRegistry

logger = get_logger(__name__)


class AgentTemplateRegistry:
    """
    Registry for agent templates/types used in MindSwarm.
    
    This registry uses the agent's agent_type as the template type, allowing
    creation of multiple instances from the same agent definition.
    For example, 'research' agent_type can spawn 'research-1', 'research-2', etc.
    """
    
    def __init__(self, agent_registry: AgentRegistry, config_path: Optional[Path] = None):
        self.agent_registry = agent_registry
        # Track instance names
        self._instance_names: Set[str] = set()
        logger.info(f"AgentTemplateRegistry init with {len(agent_registry._agents)} agents")
    
    def get_agent_for_type(self, type_name: str) -> Optional[AgentInfo]:
        """Get the agent definition for a given type (agent_type)."""
        # First try exact match by agent ID
        agent = self.agent_registry.get_agent(type_name)
        if agent:
            return agent
            
        # Then try to find by agent_type
        for agent_id, agent_def in self.agent_registry._agents.items():
            if agent_def.agent_type == type_name:
                return agent_def
                
        return None
    
    def resolve_agent_info(self, agent_type: Optional[str] = None, 
                          agent_id: Optional[str] = None) -> Optional[AgentInfo]:
        """
        Resolve agent information from either type or ID.
        
        This method supports both patterns:
        1. MindSwarm: agent_type='research' → look up by agent_type
        2. MindSwarm: agent_id='r' → get agent directly
        
        Args:
            agent_type: The agent type (role)
            agent_id: The agent ID
            
        Returns:
            The AgentInfo definition, or None if not found
        """
        # Try MindSwarm pattern first (by type/agent_type)
        if agent_type:
            agent = self.get_agent_for_type(agent_type)
            if agent:
                return agent
        
        # Fall back to MindSwarm pattern (by ID)
        if agent_id:
            agent = self.agent_registry.get_agent(agent_id)
            if agent:
                return agent
        
        return None
    
    def list_types(self) -> List[str]:
        """List all available agent types."""
        types = set()
        for agent in self.agent_registry._agents.values():
            if agent.agent_type:
                types.add(agent.agent_type)
        return sorted(types)
    
    def suggest_instance_name(self, type_name: str, existing_names: Set[str]) -> str:
        """Suggest a unique instance name for a given type."""
        # Use the type name as prefix
        prefix = type_name
        
        # Find a unique name
        if prefix not in existing_names:
            return prefix
        
        counter = 1
        while f"{prefix}-{counter}" in existing_names:
            counter += 1
        
        return f"{prefix}-{counter}"