"""Tests for the tool infrastructure."""

from typing import Any

import pytest

from mind_swarm.tools import get_tool_registry


def create_mock_tool() -> dict[str, Any]:
    """Create a mock tool for testing."""

    async def mock_execute_async(context: Any, **kwargs: Any) -> dict[str, Any]:
        """Execute the mock tool."""
        input_value = kwargs.get("input", "")
        return {
            "status": "success",
            "data": {"processed": f"Mock processed: {input_value}"},
        }

    return {
        "name": "mock_tool",
        "description": "A mock tool for testing",
        "parameters_schema": {
            "type": "object",
            "properties": {"input": {"type": "string", "description": "Test input"}},
            "required": ["input"],
        },
        "ai_prompt": "Use the mock_tool to process test input.",
        "execute_async": mock_execute_async,
        "_source_path": "/test/tools/test/mock_tool.yaml",  # For folder detection
    }


class TestToolRegistry:
    """Test the tool registry functionality."""

    def test_register_tool(self):
        """Test registering a tool."""
        registry = get_tool_registry()
        registry.reset_tools()  # Clear any existing tools

        tool = create_mock_tool()
        registry.register_tool(tool)

        assert registry.get_available_tool_count() == 1
        assert "mock_tool" in registry.get_all_tool_names()

    def test_get_tool(self):
        """Test retrieving a tool by name."""
        registry = get_tool_registry()
        registry.reset_tools()

        tool = create_mock_tool()
        registry.register_tool(tool)

        retrieved = registry.get_tool("mock_tool")
        assert retrieved is not None
        assert retrieved["name"] == "mock_tool"
        assert retrieved["description"] == "A mock tool for testing"

    def test_unregister_tool(self):
        """Test unregistering a tool."""
        registry = get_tool_registry()
        registry.reset_tools()

        tool = create_mock_tool()
        registry.register_tool(tool)
        assert registry.get_available_tool_count() == 1

        registry.unregister_tool("mock_tool")
        assert registry.get_available_tool_count() == 0

    def test_search_tools(self):
        """Test searching for tools."""
        registry = get_tool_registry()
        registry.reset_tools()

        tool = create_mock_tool()
        registry.register_tool(tool)

        # Search by name
        results = registry.search_tools("mock")
        assert len(results) == 1
        assert results[0]["name"] == "mock_tool"

        # Search by description
        results = registry.search_tools("testing")
        assert len(results) == 1

    def test_get_tool_definitions(self):
        """Test getting OpenAI-compatible tool definitions."""
        registry = get_tool_registry()
        registry.reset_tools()

        tool = create_mock_tool()
        registry.register_tool(tool)

        definitions = registry.get_all_tool_definitions()
        assert len(definitions) == 1
        assert definitions[0]["type"] == "function"
        assert definitions[0]["function"]["name"] == "mock_tool"
        assert definitions[0]["function"]["description"] == "A mock tool for testing"

    def test_get_ai_prompt_instructions(self):
        """Test generating AI prompt instructions."""
        registry = get_tool_registry()
        registry.reset_tools()

        tool = create_mock_tool()
        registry.register_tool(tool)

        instructions = registry.get_ai_prompt_instructions()
        assert "mock_tool" in instructions
        assert "Use the mock_tool to process test input" in instructions

    def test_register_invalid_tool(self):
        """Test registering invalid tools."""
        registry = get_tool_registry()

        # Test non-dict tool
        with pytest.raises(TypeError, match="Expected tool dict"):
            registry.register_tool("not a dict")

        # Test missing name
        with pytest.raises(ValueError, match="Tool must have 'name' field"):
            registry.register_tool({"description": "test"})

        # Test missing execute_async
        with pytest.raises(ValueError, match="Tool must have 'execute_async' function"):
            registry.register_tool({"name": "test", "description": "test"})

        # Test non-callable execute_async
        with pytest.raises(ValueError, match="Tool 'execute_async' must be callable"):
            registry.register_tool(
                {"name": "test", "description": "test", "execute_async": "not callable"}
            )

    @pytest.mark.asyncio
    async def test_tool_execution(self):
        """Test executing a tool."""
        tool = create_mock_tool()
        execute_fn = tool["execute_async"]

        # Execute with valid parameters
        result = await execute_fn(None, input="test data")
        assert result["status"] == "success"
        assert result["data"]["processed"] == "Mock processed: test data"

    def test_deprecated_methods(self):
        """Test that deprecated methods return empty results."""
        registry = get_tool_registry()

        # Test deprecated category method
        results = registry.get_tools_by_category("test")
        assert results == []

        # Test deprecated tool set method
        results = registry.get_tools_by_set("test")
        assert results == []


class TestToolRegistrySingleton:
    """Test the singleton behavior of the tool registry."""

    def test_singleton_instance(self):
        """Test that get_tool_registry returns the same instance."""
        registry1 = get_tool_registry()
        registry2 = get_tool_registry()

        assert registry1 is registry2

    def test_reset_instance(self):
        """Test resetting the singleton instance."""
        from mind_swarm.tools.tool_registry import ToolRegistry

        # Get initial instance
        registry1 = get_tool_registry()

        # Reset the instance
        ToolRegistry.reset_instance()

        # Get new instance
        registry2 = get_tool_registry()

        # Should be different instances
        assert registry1 is not registry2
