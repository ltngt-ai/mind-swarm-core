"""
Tool Discovery System for MindSwarm

Automatically discovers and loads tools from categorized directories.
This eliminates the need for manual tool registration in tool_sets.yaml.
"""

import importlib
import inspect
from pathlib import Path
from typing import Dict, List, Set, Type, Optional, Any
from dataclasses import dataclass

from mindswarm.tools.base_tool import BaseTool
from mindswarm.core import get_logger

logger = get_logger(__name__)


@dataclass
class ToolInfo:
    """Information about a discovered tool."""
    name: str
    class_obj: Type[BaseTool]
    module_path: str
    category: str
    description: str


@dataclass
class ToolSet:
    """A set of tools with metadata."""
    name: str
    description: str
    tools: List[ToolInfo]


class ToolDiscovery:
    """Auto-discovery system for tools based on directory structure."""
    
    def __init__(self, base_path: Optional[Path] = None):
        """Initialize the tool discovery system.
        
        Args:
            base_path: Base path for tool discovery. If None, uses default paths.
        """
        if base_path is None:
            # Default to the standard MindSwarm structure
            self.base_path = Path(__file__).parent.parent
        else:
            self.base_path = Path(base_path)
            
        # Tools are in mindswarm/tools/ with category subdirectories
        self.tools_path = self.base_path / "tools"
        self.developer_tools_path = self.base_path / "developer_tools"
        
        self._discovered_tools: Dict[str, ToolInfo] = {}
        self._tool_sets: Dict[str, ToolSet] = {}
        
        logger.info(f"Initialized tool discovery with base path: {self.base_path}")
    
    def discover_all_tools(self) -> Dict[str, ToolInfo]:
        """Discover all tools from the categorized directories.
        
        Returns:
            Dictionary mapping tool names to ToolInfo objects.
        """
        self._discovered_tools.clear()
        
        # Discover tools from categorized directories in tools/
        if self.tools_path.exists():
            self._discover_categorized_tools(self.tools_path, "tools")
        
        # Discover developer tools
        if self.developer_tools_path.exists():
            self._discover_developer_tools(self.developer_tools_path)
        
        logger.info(f"Discovered {len(self._discovered_tools)} tools total")
        
        return self._discovered_tools.copy()
    
    def _discover_categorized_tools(self, base_path: Path, tool_type: str):
        """Discover tools from categorized subdirectories.
        
        Args:
            base_path: Base path containing categorized tool directories
            tool_type: Type of tools (e.g., 'agents', 'developer')
        """
        for category_dir in base_path.iterdir():
            if not category_dir.is_dir() or category_dir.name.startswith('_'):
                continue
                
            category_name = category_dir.name
            
            # Skip __pycache__ and other special directories
            if category_name.startswith('__'):
                continue
            
            logger.debug(f"Scanning {tool_type} category: {category_name}")
            
            self._discover_tools_in_directory(category_dir, category_name, tool_type)
    
    def _discover_developer_tools(self, tools_path: Path):
        """Discover developer tools from the developer_tools directory.
        
        Args:
            tools_path: Path to developer tools directory
        """
        logger.debug(f"Scanning developer tools in: {tools_path}")
        
        self._discover_tools_in_directory(tools_path, "developer", "developer")
    
    def _discover_tools_in_directory(self, directory: Path, category: str, tool_type: str):
        """Discover tools in a specific directory.
        
        Args:
            directory: Directory to scan for tools
            category: Category name for these tools
            tool_type: Type of tools (agents, developer)
        """
        for tool_file in directory.iterdir():
            if not tool_file.is_file() or not tool_file.name.endswith('.py'):
                continue
                
            # Skip __init__.py and other special files
            if tool_file.name.startswith('__'):
                continue
            
            tool_module_name = tool_file.stem
            
            try:
                tool_info = self._load_tool_from_file(tool_file, category, tool_type)
                if tool_info:
                    self._discovered_tools[tool_info.name] = tool_info
                    
                    logger.debug(f"Loaded tool: {tool_info.name} from {category}/{tool_module_name}")
                    
            except Exception as e:
                logger.warning(f"Failed to load tool from {tool_file}: {str(e)}")
    
    def _load_tool_from_file(self, tool_file: Path, category: str, tool_type: str) -> Optional[ToolInfo]:
        """Load a tool class from a Python file.
        
        Args:
            tool_file: Path to the Python file
            category: Category name
            tool_type: Type of tools
            
        Returns:
            ToolInfo object if successful, None otherwise
        """
        # Construct module path
        relative_path = tool_file.relative_to(self.base_path)
        module_parts = list(relative_path.parts[:-1]) + [relative_path.stem]
        module_path = f"mindswarm.{'.'.join(module_parts)}"
        
        try:
            # Import the module
            module = importlib.import_module(module_path)
            
            # Find tool classes in the module
            for name, obj in inspect.getmembers(module, inspect.isclass):
                # Check if it's a BaseTool subclass (but not BaseTool itself)
                if (issubclass(obj, BaseTool) and 
                    obj != BaseTool and 
                    obj.__module__ == module_path):
                    
                    # Skip abstract base classes
                    if inspect.isabstract(obj):
                        logger.debug(f"Skipping abstract base class {name}")
                        continue
                    
                    # Create tool instance to get metadata
                    try:
                        tool_instance = obj()
                        
                        return ToolInfo(
                            name=tool_instance.name,
                            class_obj=obj,
                            module_path=module_path,
                            category=category,
                            description=tool_instance.description
                        )
                        
                    except Exception as e:
                        # Check if it's a missing YAML config error
                        if "missing required YAML config" in str(e):
                            logger.error(f"Failed to instantiate tool {name}: {str(e)}")
                        else:
                            logger.warning(f"Failed to instantiate tool {name}: {str(e)}")
                        continue
                        
        except ImportError as e:
            logger.warning(f"Failed to import module {module_path}: {str(e)}")
        
        return None
    
    def get_tools_by_category(self, category: str) -> List[ToolInfo]:
        """Get all tools in a specific category.
        
        Args:
            category: Category name
            
        Returns:
            List of ToolInfo objects for the category
        """
        return [tool for tool in self._discovered_tools.values() 
                if tool.category == category]
    
    
    def create_tool_sets_from_discovery(self) -> Dict[str, ToolSet]:
        """Create tool sets based on discovered categories.
        
        Returns:
            Dictionary mapping tool set names to ToolSet objects
        """
        self._tool_sets.clear()
        
        # Group tools by category
        categories = set(tool.category for tool in self._discovered_tools.values())
        
        for category in categories:
            tools_in_category = self.get_tools_by_category(category)
            
            if tools_in_category:
                # Create description based on category
                description = self._generate_category_description(category, tools_in_category)
                
                tool_set = ToolSet(
                    name=category,
                    description=description,
                    tools=tools_in_category
                )
                
                self._tool_sets[category] = tool_set
        
        logger.info(f"Created {len(self._tool_sets)} tool sets from discovery")
        
        return self._tool_sets.copy()
    
    def _generate_category_description(self, category: str, tools: List[ToolInfo]) -> str:
        """Generate a description for a tool category.
        
        Args:
            category: Category name
            tools: List of tools in the category
            
        Returns:
            Generated description string
        """
        category_descriptions = {
            "file_ops": "File system operations including reading, writing, and searching files",
            "communication": "Inter-agent communication and coordination tools",
            "code_execution": "Code and command execution tools",
            "analysis": "Code analysis and project structure exploration tools", 
            "external": "External service integration tools (web search, APIs)",
            "monitoring": "System monitoring and health check tools",
            "developer": "Developer and debugging tools for system analysis",
            "claude": "Claude-specific integration tools"
        }
        
        if category in category_descriptions:
            return category_descriptions[category]
        
        # Generate description based on tool names and descriptions
        tool_names = [tool.name for tool in tools[:3]]  # Use first 3 tool names
        if len(tools) > 3:
            tool_names_str = ", ".join(tool_names) + f" and {len(tools) - 3} more"
        else:
            tool_names_str = ", ".join(tool_names)
            
        return f"Tools for {category} operations including {tool_names_str}"
    
    def get_tool_by_name(self, name: str) -> Optional[ToolInfo]:
        """Get a specific tool by name.
        
        Args:
            name: Tool name
            
        Returns:
            ToolInfo object if found, None otherwise
        """
        return self._discovered_tools.get(name)
    
    def list_all_tools(self) -> List[str]:
        """Get a list of all discovered tool names.
        
        Returns:
            List of tool names
        """
        return list(self._discovered_tools.keys())
    
    def create_legacy_tool_list(self, category: str) -> List[str]:
        """Create a legacy-style tool name list for a category.
        
        This is for backward compatibility with existing tool_sets.yaml format.
        
        Args:
            category: Category name
            
        Returns:
            List of tool names in the category
        """
        tools_in_category = self.get_tools_by_category(category)
        return [tool.name for tool in tools_in_category]
    
    def export_discovery_results(self) -> Dict[str, Any]:
        """Export discovery results in a structured format.
        
        Returns:
            Dictionary containing all discovery results
        """
        return {
            "tools": {
                name: {
                    "name": tool.name,
                    "module_path": tool.module_path,
                    "category": tool.category,
                    "description": tool.description
                }
                for name, tool in self._discovered_tools.items()
            },
            "categories": {
                category: self.create_legacy_tool_list(category)
                for category in set(tool.category for tool in self._discovered_tools.values())
            },
            "tool_sets": {
                name: {
                    "name": tool_set.name,
                    "description": tool_set.description,
                    "tools": [tool.name for tool in tool_set.tools]
                }
                for name, tool_set in self._tool_sets.items()
            }
        }


# Global discovery instance
_discovery_instance: Optional[ToolDiscovery] = None


def get_tool_discovery() -> ToolDiscovery:
    """Get the global tool discovery instance.
    
    Returns:
        ToolDiscovery instance
    """
    global _discovery_instance
    if _discovery_instance is None:
        _discovery_instance = ToolDiscovery()
        _discovery_instance.discover_all_tools()
        _discovery_instance.create_tool_sets_from_discovery()
    return _discovery_instance


def refresh_tool_discovery():
    """Refresh the global tool discovery instance."""
    global _discovery_instance
    _discovery_instance = None
    return get_tool_discovery()