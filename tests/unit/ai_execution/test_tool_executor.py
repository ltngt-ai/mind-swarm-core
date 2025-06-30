"""Unit tests for ToolExecutor."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mind_swarm.services.ai_execution.ai_config import AgentContext
from mind_swarm.services.ai_execution.tool_executor import ToolExecutor


class TestToolExecutor:
    """Test ToolExecutor functionality."""

    @pytest.fixture
    def agent_context(self):
        """Create a test agent context."""
        context: AgentContext = {
            "project_id": "test-project",
            "agent_id": "test-agent",
            "agent_email": "test@example.com",
            "user_email": "user@example.com",
            "task_id": "test-task",
            "template_vars": {},
        }
        return context

    @pytest.fixture
    def executor(self, agent_context, mock_registry):
        """Create a ToolExecutor instance."""
        with patch(
            "mind_swarm.services.ai_execution.tool_executor.get_tool_registry",
            return_value=mock_registry,
        ):
            return ToolExecutor(agent_context)

    @pytest.fixture
    def mock_tool(self):
        """Create a mock dict-based tool."""
        # Create an AsyncMock that we can modify for different tests
        mock_execute = AsyncMock(return_value={"result": "success"})

        tool = {"name": "test_tool", "execute_async": mock_execute}
        return tool

    @pytest.fixture
    def mock_registry(self, mock_tool):
        """Create a mock tool registry."""
        registry = MagicMock()
        registry.get_tool = MagicMock(return_value=mock_tool)
        registry.get_all_tool_definitions = MagicMock(return_value=[])
        return registry

    @pytest.mark.asyncio
    async def test_execute_single_tool_call(self, executor, mock_tool, mock_registry):
        """Test executing a single tool call."""
        tool_calls = [
            {
                "id": "call_123",
                "function": {"name": "test_tool", "arguments": '{"param": "value"}'},
            }
        ]

        results = await executor.execute_tool_calls(tool_calls)

        assert len(results) == 1
        assert results[0]["tool_call_id"] == "call_123"
        assert results[0]["output"] == {"result": "success"}

        # Verify tool was called correctly
        mock_registry.get_tool.assert_called_once_with("test_tool")

    @pytest.mark.asyncio
    async def test_execute_multiple_tools_parallel(
        self, executor, mock_tool, mock_registry
    ):
        """Test executing multiple tools in parallel."""
        tool_calls = [
            {"id": "call_1", "function": {"name": "tool1", "arguments": '{"x": 1}'}},
            {"id": "call_2", "function": {"name": "tool2", "arguments": '{"x": 2}'}},
        ]

        # Mock different results for each call
        mock_tool["execute_async"].side_effect = [
            {"result": "result1"},
            {"result": "result2"},
        ]

        results = await executor.execute_tool_calls(tool_calls)

        assert len(results) == 2
        assert results[0]["tool_call_id"] == "call_1"
        assert results[0]["output"] == {"result": "result1"}
        assert results[1]["tool_call_id"] == "call_2"
        assert results[1]["output"] == {"result": "result2"}

    @pytest.mark.asyncio
    async def test_execute_tools_sequential_with_duplicate_ids(
        self, executor, mock_tool, mock_registry
    ):
        """Test sequential execution when duplicate IDs are detected."""
        tool_calls = [
            {"id": "duplicate_id", "function": {"name": "tool1", "arguments": "{}"}},
            {
                "id": "duplicate_id",  # Duplicate ID forces sequential
                "function": {"name": "tool2", "arguments": "{}"},
            },
        ]

        results = await executor.execute_tool_calls(tool_calls)

        assert len(results) == 2
        # Both should have executed despite duplicate IDs
        assert mock_tool["execute_async"].call_count == 2

    @pytest.mark.asyncio
    async def test_handle_invalid_json_arguments(self, executor, mock_registry):
        """Test handling of invalid JSON in tool arguments."""
        tool_calls = [
            {
                "id": "call_bad",
                "function": {"name": "test_tool", "arguments": "not valid json"},
            }
        ]

        results = await executor.execute_tool_calls(tool_calls)

        assert len(results) == 1
        assert results[0]["tool_call_id"] == "call_bad"
        assert "error" in results[0]
        assert "Invalid JSON arguments" in results[0]["error"]

    @pytest.mark.asyncio
    async def test_handle_missing_tool(self, executor, mock_registry):
        """Test handling when tool is not found in registry."""
        tool_calls = [
            {
                "id": "call_missing",
                "function": {"name": "missing_tool", "arguments": "{}"},
            }
        ]

        mock_registry.get_tool.return_value = None  # Tool not found

        with patch.object(executor, "tool_registry", mock_registry):
            results = await executor.execute_tool_calls(tool_calls)

        assert len(results) == 1
        assert results[0]["tool_call_id"] == "call_missing"
        assert "error" in results[0]
        assert "Tool not found" in results[0]["error"]

    @pytest.mark.asyncio
    async def test_handle_tool_execution_error(
        self, executor, mock_tool, mock_registry
    ):
        """Test handling when tool execution raises an error."""
        tool_calls = [
            {"id": "call_error", "function": {"name": "error_tool", "arguments": "{}"}}
        ]

        mock_tool["execute_async"].side_effect = RuntimeError("Tool failed")

        results = await executor.execute_tool_calls(tool_calls)

        assert len(results) == 1
        assert results[0]["tool_call_id"] == "call_error"
        assert "error" in results[0]
        assert "Tool failed" in results[0]["error"]

    @pytest.mark.asyncio
    async def test_handle_tool_timeout(self, executor, mock_tool, mock_registry):
        """Test handling tool execution timeout."""
        tool_calls = [
            {"id": "call_timeout", "function": {"name": "slow_tool", "arguments": "{}"}}
        ]

        async def slow_execution(context, **kwargs):
            await asyncio.sleep(5)  # Longer than timeout
            return {"never": "reached"}

        mock_tool["execute_async"] = slow_execution

        with patch(
            "mind_swarm.tools.tool_registry.get_tool_registry",
            return_value=mock_registry,
        ):
            results = await executor.execute_tool_calls(tool_calls, timeout=0.1)

        assert len(results) == 1
        assert results[0]["tool_call_id"] == "call_timeout"
        assert "error" in results[0]
        assert "timed out" in results[0]["error"]

    @pytest.mark.asyncio
    async def test_empty_tool_calls(self, executor):
        """Test handling empty tool calls list."""
        results = await executor.execute_tool_calls([])
        assert results == []

    @pytest.mark.asyncio
    async def test_tool_context_setting(self, executor, mock_tool, mock_registry):
        """Test that tool context is properly set."""
        tool_calls = [
            {
                "id": "call_context",
                "function": {"name": "context_tool", "arguments": "{}"},
            }
        ]

        with patch(
            "mind_swarm.tools.tool_registry.get_tool_registry",
            return_value=mock_registry,
        ):
            await executor.execute_tool_calls(tool_calls)

        # Verify context was passed to execute_async
        mock_tool["execute_async"].assert_called_once()
        # First argument should be the ToolContext
        context_arg = mock_tool["execute_async"].call_args[0][0]
        # The context is now a ToolContext object
        assert context_arg.agent_id == "test-agent"
        assert context_arg.project_id == "test-project"
        assert context_arg.user_email == "user@example.com"

    @pytest.mark.asyncio
    async def test_missing_function_name(self, executor, mock_registry):
        """Test handling tool call with missing function name."""
        tool_calls = [
            {
                "id": "call_noname",
                "function": {
                    # Missing "name" field
                    "arguments": "{}"
                },
            }
        ]

        results = await executor.execute_tool_calls(tool_calls)

        assert len(results) == 1
        assert results[0]["error"] == "Missing function name for tool call call_noname"

    @pytest.mark.asyncio
    async def test_parallel_execution_with_exceptions(
        self, executor, mock_tool, mock_registry
    ):
        """Test parallel execution where some tools fail."""
        tool_calls = [
            {"id": "call_1", "function": {"name": "tool1", "arguments": "{}"}},
            {"id": "call_2", "function": {"name": "tool2", "arguments": "{}"}},
            {"id": "call_3", "function": {"name": "tool3", "arguments": "{}"}},
        ]

        # First succeeds, second fails, third succeeds
        mock_tool["execute_async"].side_effect = [
            {"result": "success1"},
            RuntimeError("Tool 2 failed"),
            {"result": "success3"},
        ]

        results = await executor.execute_tool_calls(tool_calls)

        assert len(results) == 3
        assert results[0]["output"] == {"result": "success1"}
        assert "error" in results[1]
        assert "Tool 2 failed" in results[1]["error"]
        assert results[2]["output"] == {"result": "success3"}
