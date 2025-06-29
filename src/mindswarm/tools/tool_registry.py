"""
Tool registry for managing AI-usable tools.

This provides a simple registry for tool management without
runtime dependencies. Tools are now dict objects with YAML metadata
and execute_async functions.
"""

from typing import Any

from ..core import get_logger

logger = get_logger(__name__)


class ToolRegistry:
    """
    Central registry for managing AI-usable tools.

    Tools are now dictionaries containing:
    - name: str
    - description: str
    - parameters_schema: dict
    - ai_prompt: str
    - execute_async: Callable
    - Other YAML metadata
    """

    _instance: "ToolRegistry | None" = None

    def __new__(cls) -> "ToolRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return

        self._registered_tools: dict[str, dict[str, Any]] = {}
        self._initialized: bool = True

        logger.info("Initialized tool registry")

    def register_tool(self, tool: dict[str, Any]) -> None:
        """Register a tool dictionary."""
        if not isinstance(tool, dict):
            raise TypeError(f"Expected tool dict, got {type(tool)}")

        if "name" not in tool:
            raise ValueError("Tool must have 'name' field")

        if "execute_async" not in tool:
            raise ValueError("Tool must have 'execute_async' function")

        if not callable(tool["execute_async"]):
            raise ValueError("Tool 'execute_async' must be callable")

        tool_name = tool["name"]
        self._registered_tools[tool_name] = tool
        logger.debug(f"Registered tool: {tool_name}")

    def unregister_tool(self, tool_name: str) -> None:
        """Unregister a tool by name."""
        if tool_name in self._registered_tools:
            del self._registered_tools[tool_name]
            logger.info(f"Tool '{tool_name}' unregistered successfully.")
        else:
            logger.warning(f"Tool '{tool_name}' not found in registry.")

    def get_tool(self, name: str) -> dict[str, Any] | None:
        """Get a tool by name."""
        return self._registered_tools.get(name)

    def get_tools_by_names(self, names: list[str]) -> dict[str, dict[str, Any]]:
        """Get multiple tools by name."""
        result = {}
        for name in names:
            tool = self.get_tool(name)
            if tool:
                result[name] = tool
        return result

    def get_all_tools(self) -> dict[str, dict[str, Any]]:
        """Get all registered tools."""
        return self._registered_tools.copy()

    def get_all_tool_names(self) -> list[str]:
        """Get names of all registered tools."""
        return list(self._registered_tools.keys())

    def get_available_tool_count(self) -> int:
        """Get the count of available tools."""
        return len(self._registered_tools)

    def get_tools_by_category(self, category: str) -> list[dict[str, Any]]:
        """Get all tools in a specific category. DEPRECATED: Categories removed."""
        logger.warning(
            "get_tools_by_category is deprecated - categories removed from tool architecture"
        )
        return []

    def get_tools_by_set(self, tool_set: str) -> list[dict[str, Any]]:
        """Get all tools in a specific tool set. DEPRECATED: Tool sets removed."""
        logger.warning(
            "get_tools_by_set is deprecated - tool sets removed from tool architecture"
        )
        return []

    def search_tools(self, query: str) -> list[dict[str, Any]]:
        """Search for tools by name or description."""
        query_lower = query.lower()
        matching_tools = []

        for tool in self._registered_tools.values():
            tool_name = tool.get("name", "")
            tool_description = tool.get("description", "")

            if (
                query_lower in tool_name.lower()
                or query_lower in tool_description.lower()
            ):
                matching_tools.append(tool)

        return matching_tools

    def get_ai_prompt_instructions(self, tool_names: list[str] | None = None) -> str:
        """
        Get AI prompt instructions for specified tools.

        Args:
            tool_names: List of tool names to include, or None for all tools

        Returns:
            Formatted instructions for AI agents
        """
        if tool_names:
            tools = [
                tool for name in tool_names if (tool := self.get_tool(name)) is not None
            ]
        else:
            tools = list(self._registered_tools.values())

        if not tools:
            logger.error("No tools available for prompt generation")
            return "No tools are currently available."

        # Build formatted instructions (no categories)
        sections = []

        sections.append("Here are your available tools:")
        sections.append("")

        # Quick reference
        sections.append("## Quick Reference")
        sections.append("")
        tool_names_str = [
            f"`{t.get('name', 'unknown')}`"
            for t in sorted(tools, key=lambda t: t.get("name", ""))
        ]
        sections.append(f"**All Tools:** {', '.join(tool_names_str)}")
        sections.append("")

        # Detailed instructions
        sections.append("=" * 60)
        sections.append("## Available Tools")
        sections.append("=" * 60)
        sections.append("")

        for tool in sorted(tools, key=lambda t: t.get("name", "")):
            sections.append("-" * 40)
            sections.append(f"### {tool.get('name', 'unknown')}")
            sections.append("")

            # Use ai_prompt from YAML
            ai_prompt = tool.get("ai_prompt", "No AI prompt available")
            sections.append(ai_prompt)
            sections.append("")

        return "\n".join(sections)

    def get_all_tool_definitions(self) -> list[dict[str, Any]]:
        """
        Returns a list of OpenAI-compatible JSON definitions for all tools.
        """
        definitions = []
        for tool in self._registered_tools.values():
            # Convert tool dict to OpenAI tool definition format
            definition = {
                "type": "function",
                "function": {
                    "name": tool.get("name", "unknown"),
                    "description": tool.get("description", ""),
                    "parameters": tool.get("parameters_schema", {}),
                },
            }
            definitions.append(definition)
        return definitions

    def get_filtered_tools(self, criteria: dict[str, Any]) -> list[dict[str, Any]]:
        """
        Retrieves a list of tools matching the given criteria.

        Example criteria: {"name_pattern": "read_.*"}
        """
        filtered_list = []

        for tool in self._registered_tools.values():
            match = True

            # Category filtering removed - warn if used
            if "category" in criteria:
                logger.warning(
                    "Category filtering is deprecated - ignoring category criteria"
                )

            # Filter by name pattern
            if match and "name_pattern" in criteria:
                try:
                    import re

                    tool_name = tool.get("name", "")
                    if not re.match(criteria["name_pattern"], tool_name):
                        match = False
                except Exception:
                    logger.warning(
                        f"Invalid regex pattern '{criteria['name_pattern']}'"
                    )
                    match = False

            if match:
                filtered_list.append(tool)

        return filtered_list

    def reset_tools(self) -> None:
        """Clear all registered tools."""
        self._registered_tools.clear()
        logger.info("All registered tools have been cleared.")

    @classmethod
    def reset_instance(cls) -> None:
        """Reset the singleton instance for testing."""
        global _registry
        if cls._instance is not None:
            cls._instance._registered_tools.clear()
        cls._instance = None
        _registry = None


# Singleton accessor
_registry = None


def get_tool_registry() -> ToolRegistry:
    """Get the singleton tool registry instance."""
    global _registry
    if _registry is None:
        _registry = ToolRegistry()
    return _registry
