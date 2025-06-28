"""Tests for the tool infrastructure."""

from typing import Any

import pytest
from mindswarm.tools import BaseTool, get_tool_registry


class MockTool(BaseTool):
    """Mock tool for testing."""

    def __init__(self):
        super().__init__()
        self._parameters_schema = {
            "type": "object",
            "properties": {"input": {"type": "string", "description": "Test input"}},
            "required": ["input"],
        }
        # Add mock YAML metadata for testing
        self._yaml_metadata = {
            "ai_prompt": "Use the mock_tool to process test input.",
            "description": "A mock tool for testing",
        }

    @property
    def name(self) -> str:
        return "mock_tool"

    @property
    def description(self) -> str:
        return "A mock tool for testing"

    @property
    def parameters_schema(self) -> dict[str, Any]:
        return self._parameters_schema

    @parameters_schema.setter
    def parameters_schema(self, value: dict[str, Any]) -> None:
        self._parameters_schema = value

    @property
    def category(self) -> str:
        return "test_tools"

    async def execute_async(self, **kwargs: Any) -> dict[str, Any]:
        """Execute the mock tool."""
        error = self.validate_parameters(**kwargs)
        if error:
            return {"status": "error", "message": error}

        return {"status": "success", "message": f"Processed: {kwargs.get('input')}"}


class TestBaseTool:
    """Test the base tool functionality."""

    def test_tool_properties(self):
        """Test basic tool properties."""
        tool = MockTool()
        assert tool.name == "mock_tool"
        assert tool.description == "A mock tool for testing"
        assert tool.category == "test_tools"

    def test_parameter_validation(self):
        """Test parameter validation."""
        tool = MockTool()

        # Valid parameters
        assert tool.validate_parameters(input="test") is None

        # Missing required parameter
        error = tool.validate_parameters()
        assert error == "Required parameter 'input' is missing"

        # Extra parameters when additionalProperties is False
        schema = tool.parameters_schema.copy()
        schema["additionalProperties"] = False
        tool.parameters_schema = schema
        error = tool.validate_parameters(input="test", extra="param")
        assert error is not None
        assert "Unknown parameters: extra" in error

    def test_openai_tool_definition(self):
        """Test OpenAI tool definition generation."""
        tool = MockTool()
        definition = tool.get_openai_tool_definition()

        assert definition["type"] == "function"
        assert definition["function"]["name"] == "mock_tool"
        assert definition["function"]["description"] == "A mock tool for testing"
        assert definition["function"]["parameters"] == tool.parameters_schema

    def test_context_handling(self):
        """Test context get/set."""
        from mindswarm.tools.tool_context import ToolContext

        tool = MockTool()
        assert tool.context is None

        context = ToolContext(agent_id="test_agent", project_id="test_project")
        tool.set_context(context)
        # Context is now a ToolContext object
        assert tool.context is not None
        assert tool.context.agent_id == "test_agent"
        assert tool.context.project_id == "test_project"

    @pytest.mark.asyncio
    async def test_execute_async(self):
        """Test async execution."""
        tool = MockTool()

        # Successful execution
        result = await tool.execute_async(input="hello")
        assert result["status"] == "success"
        assert result["message"] == "Processed: hello"

        # Error execution
        result = await tool.execute_async()
        assert result["status"] == "error"
        assert "Required parameter 'input' is missing" in result["message"]


class TestToolRegistry:
    """Test the tool registry."""

    def setup_method(self):
        """Reset registry before each test."""
        from mindswarm.tools.tool_registry import ToolRegistry

        ToolRegistry.reset_instance()

    def test_singleton_pattern(self):
        """Test that registry is a singleton."""
        registry1 = get_tool_registry()
        registry2 = get_tool_registry()
        assert registry1 is registry2

    def test_register_and_get_tool(self):
        """Test registering and retrieving tools."""
        registry = get_tool_registry()
        tool = MockTool()

        # Register tool
        registry.register_tool(tool)

        # Get tool by name
        retrieved = registry.get_tool("mock_tool")
        assert retrieved is tool

        # Get non-existent tool
        assert registry.get_tool("non_existent") is None

    def test_get_tools_by_category(self):
        """Test getting tools by category."""
        registry = get_tool_registry()
        tool1 = MockTool()
        registry.register_tool(tool1)

        # Create another mock tool with different category
        class AnotherMockTool(MockTool):
            @property
            def name(self):
                return "another_mock"

            @property
            def category(self):
                return "other_category"

        tool2 = AnotherMockTool()
        registry.register_tool(tool2)

        # Get by category
        test_tools = registry.get_tools_by_category("test_tools")
        assert len(test_tools) == 1
        assert test_tools[0].name == "mock_tool"

        other_tools = registry.get_tools_by_category("other_category")
        assert len(other_tools) == 1
        assert other_tools[0].name == "another_mock"

    def test_search_tools(self):
        """Test searching tools."""
        registry = get_tool_registry()
        registry.reset_tools()  # Clear any existing tools
        tool = MockTool()
        registry.register_tool(tool)

        # Search by name
        results = registry.search_tools("mock")
        assert len(results) == 1
        assert results[0].name == "mock_tool"

        # Search by description
        results = registry.search_tools("testing")
        assert len(results) == 1
        assert results[0].name == "mock_tool"

        # No match
        results = registry.search_tools("xyz")
        assert len(results) == 0

    def test_unregister_tool(self):
        """Test unregistering tools."""
        registry = get_tool_registry()
        tool = MockTool()

        registry.register_tool(tool)
        assert registry.get_tool("mock_tool") is not None

        registry.unregister_tool("mock_tool")
        assert registry.get_tool("mock_tool") is None

    def test_ai_prompt_instructions(self):
        """Test AI prompt generation."""
        registry = get_tool_registry()
        tool = MockTool()
        registry.register_tool(tool)

        instructions = registry.get_ai_prompt_instructions()
        assert "mock_tool" in instructions
        assert "Test Tools" in instructions
        assert tool.description in instructions
