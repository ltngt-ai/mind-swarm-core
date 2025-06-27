"""
Tool registry for managing AI-usable tools.

This provides a simple registry for tool management without
runtime dependencies.
"""

import importlib
from typing import Dict, Any, List, Optional, Set

from .base_tool import BaseTool
from ..core import get_logger

logger = get_logger(__name__)


class ToolRegistry:
    """
    Central registry for managing AI-usable tools.
    """
    _instance: Optional['ToolRegistry'] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ToolRegistry, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
            
        self._registered_tools: Dict[str, BaseTool] = {}
        self._initialized = True
        
        logger.info(f"Initialized tool registry")
    
    def register_tool(self, tool: BaseTool) -> None:
        """Register a tool instance."""
        tool_name = tool.name
        self._registered_tools[tool_name] = tool
        logger.debug(f"Registered tool: {tool_name}")
    
    def unregister_tool(self, tool_name: str) -> None:
        """Unregister a tool by name."""
        if tool_name in self._registered_tools:
            del self._registered_tools[tool_name]
            logger.info(f"Tool '{tool_name}' unregistered successfully.")
        else:
            logger.warning(f"Tool '{tool_name}' not found in registry.")
    
    def get_tool(self, name: str) -> Optional[BaseTool]:
        """Get a tool by name."""
        return self._registered_tools.get(name)
    
    def get_tools_by_names(self, names: List[str]) -> Dict[str, BaseTool]:
        """Get multiple tools by name."""
        result = {}
        for name in names:
            tool = self.get_tool(name)
            if tool:
                result[name] = tool
        return result
    
    def get_all_tools(self) -> Dict[str, BaseTool]:
        """Get all registered tools."""
        return self._registered_tools.copy()
    
    def get_all_tool_names(self) -> List[str]:
        """Get names of all registered tools."""
        return list(self._registered_tools.keys())
    
    def get_available_tool_count(self) -> int:
        """Get the count of available tools."""
        return len(self._registered_tools)
    
    def get_tools_by_category(self, category: str) -> List[BaseTool]:
        """Get all tools in a specific category."""
        tools = [
            tool for tool in self._registered_tools.values()
            if tool.category == category
        ]
        logger.debug(f"Category '{category}' has {len(tools)} tools: {[t.name for t in tools]}")
        return tools
    
    def get_tools_by_set(self, tool_set: str) -> List[BaseTool]:
        """Get all tools in a specific tool set (same as category for now)."""
        return self.get_tools_by_category(tool_set)
    
    def get_tools_for_agent(self, tool_sets: Optional[List[str]] = None,
                           allow_tools: Optional[List[str]] = None,
                           deny_tools: Optional[List[str]] = None) -> List[BaseTool]:
        """Get tools for an agent based on tool sets and allow/deny lists.
        
        This implements the precedence: deny > allow > tool_sets
        
        Args:
            tool_sets: List of tool set names
            allow_tools: Explicit list of allowed tool names
            deny_tools: Explicit list of denied tool names
            
        Returns:
            List of BaseTool instances the agent can use
        """
        all_tools = set()
        
        logger.info(f"get_tools_for_agent called with tool_sets={tool_sets}")
        
        # Start with tool sets
        if tool_sets:
            for set_name in tool_sets:
                set_tools = self.get_tools_by_set(set_name)
                logger.info(f"Tool set '{set_name}' has {len(set_tools)} tools: {[t.name for t in set_tools]}")
                all_tools.update(set_tools)
        
        logger.info(f"Total tools before filtering: {len(all_tools)}")
        
        # Apply allow list (if specified, only these tools are allowed)
        if allow_tools:
            allowed_names = set(allow_tools)
            all_tools = {tool for tool in all_tools if tool.name in allowed_names}
            logger.info(f"After allow list filter: {len(all_tools)} tools")
        
        # Apply deny list (always takes precedence)
        if deny_tools:
            denied_names = set(deny_tools)
            all_tools = {tool for tool in all_tools if tool.name not in denied_names}
            logger.info(f"After deny list filter: {len(all_tools)} tools")
        
        logger.info(f"Returning {len(all_tools)} tools: {[t.name for t in all_tools]}")
        return list(all_tools)
    
    def search_tools(self, query: str) -> List[BaseTool]:
        """Search for tools by name or description."""
        query_lower = query.lower()
        matching_tools = []
        
        for tool in self._registered_tools.values():
            if (query_lower in tool.name.lower() or 
                query_lower in tool.description.lower()):
                matching_tools.append(tool)
        
        return matching_tools
    
    def get_ai_prompt_instructions_for_agent(self, tool_sets: Optional[List[str]] = None,
                                            allow_tools: Optional[List[str]] = None,
                                            deny_tools: Optional[List[str]] = None) -> str:
        """Get AI prompt instructions for tools available to a specific agent.
        
        Args:
            tool_sets: List of tool set names
            allow_tools: Explicit list of allowed tool names
            deny_tools: Explicit list of denied tool names
            
        Returns:
            Formatted instructions for AI agents
        """
        # Get the tools this agent can use
        agent_tools = self.get_tools_for_agent(tool_sets, allow_tools, deny_tools)
        
        if not agent_tools:
            logger.error(f"No tools available for agent with tool_sets={tool_sets}")
            # Return empty string instead of raising to avoid breaking agents
            return "No tools available."
        
        # Convert to tool names list and delegate to existing method
        tool_names = [tool.name for tool in agent_tools]
        return self.get_ai_prompt_instructions(tool_names)
    
    def get_ai_prompt_instructions(self, tool_names: Optional[List[str]] = None) -> str:
        """
        Get AI prompt instructions for specified tools.
        
        Args:
            tool_names: List of tool names to include, or None for all tools
            
        Returns:
            Formatted instructions for AI agents
        """
        if tool_names:
            tools = [self.get_tool(name) for name in tool_names if self.get_tool(name)]
        else:
            tools = list(self._registered_tools.values())
        
        if not tools:
            logger.error("No tools available for prompt generation")
            return "No tools are currently available."
        
        # Group tools by category
        tools_by_category = {}
        for tool in tools:
            category = tool.category or "Other"
            if category not in tools_by_category:
                tools_by_category[category] = []
            tools_by_category[category].append(tool)
        
        # Build formatted instructions
        sections = []
        
        sections.append("Here are your available tools, organized by category:")
        sections.append("")
        
        # Quick reference
        sections.append("## Quick Reference")
        sections.append("")
        for category, cat_tools in sorted(tools_by_category.items()):
            tool_names_str = [f"`{t.name}`" for t in sorted(cat_tools, key=lambda t: t.name)]
            sections.append(f"**{category.replace('_', ' ').title()}:** {', '.join(tool_names_str)}")
        sections.append("")
        
        # Detailed instructions
        for category, cat_tools in sorted(tools_by_category.items()):
            sections.append("=" * 60)
            sections.append(f"## {category.replace('_', ' ').title()} Tools")
            sections.append("=" * 60)
            sections.append("")
            
            for tool in sorted(cat_tools, key=lambda t: t.name):
                sections.append("-" * 40)
                sections.append(f"### {tool.name}")
                sections.append("")
                sections.append(tool.get_ai_prompt_instructions())
                sections.append("")
        
        return "\n".join(sections)
    
    def get_all_ai_prompt_instructions(self) -> str:
        """
        Get AI prompt instructions for all tools.
        
        Returns:
            Formatted instructions for all registered tools
        """
        return self.get_ai_prompt_instructions()
    
    def get_all_tool_definitions(self) -> List[Dict[str, Any]]:
        """
        Returns a list of OpenAI-compatible JSON definitions for all tools.
        """
        return [tool.get_openai_tool_definition() for tool in self._registered_tools.values()]
    
    def get_filtered_tools(self, criteria: Dict[str, Any]) -> List[BaseTool]:
        """
        Retrieves a list of tools matching the given criteria.
        
        Example criteria: {"category": "file_ops", "name_pattern": "read_.*"}
        """
        filtered_list = []
        
        for tool in self._registered_tools.values():
            match = True
            
            # Filter by category
            if "category" in criteria:
                if tool.category != criteria["category"]:
                    match = False
            
            # Filter by name pattern
            if match and "name_pattern" in criteria:
                try:
                    import re
                    if not re.match(criteria["name_pattern"], tool.name):
                        match = False
                except re.error:
                    logger.warning(f"Invalid regex pattern '{criteria['name_pattern']}'")
                    match = False
            
            if match:
                filtered_list.append(tool)
                
        return filtered_list
    
    def reset_tools(self):
        """Clear all registered tools."""
        self._registered_tools.clear()
        logger.info("All registered tools have been cleared.")
    
    @classmethod
    def reset_instance(cls):
        """Reset the singleton instance for testing."""
        if cls._instance is not None:
            cls._instance._registered_tools.clear()
        cls._instance = None


# Singleton accessor
_registry = None

def get_tool_registry() -> ToolRegistry:
    """Get the singleton tool registry instance."""
    global _registry
    if _registry is None:
        _registry = ToolRegistry()
    return _registry