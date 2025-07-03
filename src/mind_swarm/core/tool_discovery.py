"""
Tool Discovery System for Mind-Swarm

DEPRECATED: This module is deprecated and will be removed.
Tools are now discovered by the RuntimeLoader using YAML + execute_async functions.
This old discovery system was based on BaseTool classes which have been removed.

Automatically discovers and loads tools from categorized directories.
This eliminates the need for manual tool registration in tool_sets.yaml.
"""

# TODO: Remove this file once all references are cleaned up
import importlib
import inspect
import warnings
from dataclasses import dataclass
from pathlib import Path

from mind_swarm.core import get_logger

# from mind_swarm.tools.base_tool import BaseTool  # BaseTool removed

logger = get_logger(__name__)

# Issue deprecation warning when module is imported
warnings.warn(
    "tool_discovery module is deprecated. Use RuntimeLoader for tool discovery.",
    DeprecationWarning,
    stacklevel=2,
)


# Stub type to prevent import errors
class BaseTool:
    """Stub class - BaseTool has been removed."""

    # Add stub attributes to satisfy mypy
    name: str = "stub"
    description: str = "stub"


@dataclass
class ToolInfo:
    """Information about a discovered tool."""

    name: str
    class_obj: type[BaseTool]
    module_path: str
    category: str
    description: str


@dataclass
class ToolSet:
    """A set of tools with metadata."""

    name: str
    description: str
    tools: list[ToolInfo]


class ToolDiscovery:
    """Auto-discovery system for tools based on directory structure."""

    def __init__(self, base_path: Path | None = None):
        """Initialize the tool discovery system.

        Args:
            base_path: Base path for tool discovery. If None, uses default paths.
        """
        if base_path is None:
            # Default to the standard Mind-Swarm structure
            self.base_path = Path(__file__).parent.parent / "tools"
        else:
            self.base_path = base_path

        self._discovered_tools: dict[str, ToolInfo] = {}
        self._discovered_tool_sets: dict[str, ToolSet] = {}
        self._category_tool_mapping: dict[str, list[str]] = {}

    def discover_tools(self) -> dict[str, ToolInfo]:
        """Discover all tools in the tools directory.

        Returns:
            Dictionary mapping tool names to ToolInfo objects.
        """
        logger.info("Starting tool discovery...")
        self._discovered_tools = {}
        self._category_tool_mapping = {}

        # Look for tool categories (subdirectories)
        for category_dir in self.base_path.iterdir():
            if category_dir.is_dir() and not category_dir.name.startswith("_"):
                self._discover_tools_in_category(category_dir.name)

        logger.info(f"Discovered {len(self._discovered_tools)} tools")
        return self._discovered_tools

    def _discover_tools_in_category(self, category: str) -> None:
        """Discover tools in a specific category directory.

        Args:
            category: Category name (directory name).
        """
        category_path = self.base_path / category
        discovered_in_category = []

        for tool_file in category_path.glob("*.py"):
            if tool_file.name.startswith("_"):
                continue

            tool_info = self._load_tool_from_file(tool_file, category)
            if tool_info:
                self._discovered_tools[tool_info.name] = tool_info
                discovered_in_category.append(tool_info.name)

        if discovered_in_category:
            self._category_tool_mapping[category] = discovered_in_category
            logger.info(
                f"Discovered {len(discovered_in_category)} tools in category '{category}'"
            )

    def _load_tool_from_file(self, file_path: Path, category: str) -> ToolInfo | None:
        """Load a tool from a Python file.

        Args:
            file_path: Path to the Python file.
            category: Category name.

        Returns:
            ToolInfo object if a valid tool is found, None otherwise.
        """
        try:
            # Create module name
            module_name = f"mindswarm.tools.{category}.{file_path.stem}"

            # Import the module
            spec = importlib.util.spec_from_file_location(module_name, file_path)
            if spec is None or spec.loader is None:
                return None

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            # Find BaseTool subclass
            for attr_name, attr_value in inspect.getmembers(module):
                if (
                    inspect.isclass(attr_value)
                    and issubclass(attr_value, BaseTool)
                    and attr_value != BaseTool
                ):
                    # Found a tool class
                    tool_class = attr_value
                    tool_instance = tool_class()

                    return ToolInfo(
                        name=getattr(tool_instance, "name", attr_name.lower()),
                        class_obj=tool_class,
                        module_path=module_name,
                        category=category,
                        description=getattr(
                            tool_instance, "description", "No description"
                        ),
                    )

        except Exception as e:
            logger.error(f"Failed to load tool from {file_path}: {e}")

        return None

    def discover_tool_sets(self) -> dict[str, ToolSet]:
        """Discover tool sets based on categories and tools.

        Returns:
            Dictionary mapping tool set names to ToolSet objects.
        """
        if not self._discovered_tools:
            self.discover_tools()

        self._discovered_tool_sets = {}

        # Create a tool set for each category
        for category, tool_names in self._category_tool_mapping.items():
            tools = [self._discovered_tools[name] for name in tool_names]
            tool_set = ToolSet(
                name=category,
                description=f"Tools in the {category} category",
                tools=tools,
            )
            self._discovered_tool_sets[category] = tool_set

        return self._discovered_tool_sets

    def get_tool_by_name(self, name: str) -> ToolInfo | None:
        """Get a tool by its name.

        Args:
            name: Tool name.

        Returns:
            ToolInfo object if found, None otherwise.
        """
        return self._discovered_tools.get(name)

    def get_tools_by_category(self, category: str) -> list[ToolInfo]:
        """Get all tools in a category.

        Args:
            category: Category name.

        Returns:
            List of ToolInfo objects in the category.
        """
        tool_names = self._category_tool_mapping.get(category, [])
        return [self._discovered_tools[name] for name in tool_names]

    def get_tool_set(self, name: str) -> ToolSet | None:
        """Get a tool set by name.

        Args:
            name: Tool set name.

        Returns:
            ToolSet object if found, None otherwise.
        """
        return self._discovered_tool_sets.get(name)


# Global tool discovery instance
_tool_discovery: ToolDiscovery | None = None


def get_tool_discovery() -> ToolDiscovery:
    """Get the global tool discovery instance.

    Returns:
        The tool discovery instance.
    """
    global _tool_discovery
    if _tool_discovery is None:
        _tool_discovery = ToolDiscovery()
    return _tool_discovery
