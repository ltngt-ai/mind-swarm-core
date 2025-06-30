"""Unit tests for MessageManager."""

import json
from unittest.mock import AsyncMock, MagicMock, call

import pytest

from mind_swarm.services.ai_execution.message_manager import MessageManager


class TestMessageManager:
    """Test MessageManager functionality."""

    @pytest.fixture
    def manager(self):
        """Create a MessageManager instance."""
        return MessageManager()

    @pytest.fixture
    def mock_context_provider(self):
        """Create a mock context provider."""
        provider = MagicMock()
        provider.store_message = MagicMock()
        provider.begin_atomic = MagicMock()
        provider.commit_atomic = MagicMock()
        provider.rollback_atomic = MagicMock()
        provider.get_token_count = MagicMock(return_value=1000)
        provider.max_tokens = 10000
        return provider

    @pytest.mark.asyncio
    async def test_store_messages_basic(self, manager, mock_context_provider):
        """Test basic message storage."""
        await manager.store_messages_atomically(
            mock_context_provider, "Hello AI", "Hello human!", None, None
        )

        # Should store user and assistant messages
        calls = mock_context_provider.store_message.call_args_list
        assert len(calls) == 2

        # Check user message
        assert calls[0][0][0]["role"] == "user"
        assert calls[0][0][0]["content"] == "Hello AI"

        # Check assistant message
        assert calls[1][0][0]["role"] == "assistant"
        assert calls[1][0][0]["content"] == "Hello human!"

    @pytest.mark.asyncio
    async def test_store_messages_with_reasoning(self, manager, mock_context_provider):
        """Test storing messages with reasoning content."""
        await manager.store_messages_atomically(
            mock_context_provider,
            "What is 2+2?",
            "The answer is 4",
            None,
            "Let me calculate: 2+2 = 4",
        )

        calls = mock_context_provider.store_message.call_args_list
        assistant_msg = calls[1][0][0]

        assert assistant_msg["content"] == "The answer is 4"
        assert assistant_msg["reasoning"] == "Let me calculate: 2+2 = 4"

    @pytest.mark.asyncio
    async def test_store_messages_with_tool_results(
        self, manager, mock_context_provider
    ):
        """Test storing messages with tool results."""
        tool_results = [
            {"tool_call_id": "call_123", "output": {"result": "success", "data": 42}},
            {"tool_call_id": "call_456", "error": "Tool failed"},
        ]

        await manager.store_messages_atomically(
            mock_context_provider,
            "Use some tools",
            "I'll use tools",
            tool_results,
            None,
        )

        calls = mock_context_provider.store_message.call_args_list
        assert len(calls) == 4  # user, assistant, 2 tool results

        # Check first tool result
        tool_msg_1 = calls[2][0][0]
        assert tool_msg_1["role"] == "tool"
        assert tool_msg_1["tool_call_id"] == "call_123"
        content_1 = json.loads(tool_msg_1["content"])
        assert content_1["result"] == "success"

        # Check second tool result (error)
        tool_msg_2 = calls[3][0][0]
        assert tool_msg_2["role"] == "tool"
        assert tool_msg_2["tool_call_id"] == "call_456"
        assert tool_msg_2["content"] == "Error: Tool failed"

    @pytest.mark.asyncio
    async def test_atomic_operations(self, manager, mock_context_provider):
        """Test atomic operation calls."""
        await manager.store_messages_atomically(
            mock_context_provider, "Test", "Response", None, None
        )

        mock_context_provider.begin_atomic.assert_called_once()
        mock_context_provider.commit_atomic.assert_called_once()
        mock_context_provider.rollback_atomic.assert_not_called()

    @pytest.mark.asyncio
    async def test_atomic_rollback_on_error(self, manager, mock_context_provider):
        """Test atomic rollback on error."""
        mock_context_provider.store_message.side_effect = RuntimeError("Storage failed")

        with pytest.raises(RuntimeError):
            await manager.store_messages_atomically(
                mock_context_provider, "Test", "Response", None, None
            )

        mock_context_provider.begin_atomic.assert_called_once()
        mock_context_provider.rollback_atomic.assert_called_once()
        mock_context_provider.commit_atomic.assert_not_called()

    @pytest.mark.asyncio
    async def test_format_tool_result_string(self, manager):
        """Test formatting string tool results."""
        result = {"output": "Simple string result"}
        formatted = manager._format_tool_result(result)
        assert formatted == "Simple string result"

    @pytest.mark.asyncio
    async def test_format_tool_result_dict(self, manager):
        """Test formatting dict tool results."""
        result = {"output": {"key": "value", "nested": {"data": 123}}}
        formatted = manager._format_tool_result(result)
        parsed = json.loads(formatted)
        assert parsed["key"] == "value"
        assert parsed["nested"]["data"] == 123

    @pytest.mark.asyncio
    async def test_format_tool_result_error(self, manager):
        """Test formatting error tool results."""
        result = {"error": "Something went wrong"}
        formatted = manager._format_tool_result(result)
        assert formatted == "Error: Something went wrong"

    @pytest.mark.asyncio
    async def test_format_tool_result_no_output(self, manager):
        """Test formatting tool result with no output."""
        result = {"some_other_field": "value"}
        formatted = manager._format_tool_result(result)
        assert formatted == "No output"

    @pytest.mark.asyncio
    async def test_validate_context_size_valid(self, manager):
        """Test context validation with valid messages."""
        messages = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi there"},
        ]

        is_valid, error = await manager.validate_context_size(messages)
        assert is_valid
        assert error == ""

    @pytest.mark.asyncio
    async def test_validate_context_size_too_many(self, manager):
        """Test context validation with too many messages."""
        messages = [{"role": "user", "content": f"Message {i}"} for i in range(1001)]

        is_valid, error = await manager.validate_context_size(messages)
        assert not is_valid
        assert "Too many messages" in error

    @pytest.mark.asyncio
    async def test_validate_context_size_empty(self, manager):
        """Test context validation with no messages."""
        is_valid, error = await manager.validate_context_size([])
        assert not is_valid
        assert error == "No messages provided"

    @pytest.mark.asyncio
    async def test_validate_context_invalid_structure(self, manager):
        """Test context validation with invalid message structure."""
        messages = [
            {"role": "user", "content": "Valid"},
            "Invalid message",  # Not a dict
            {"content": "Missing role"},  # Missing role
            {"role": "assistant"},  # Missing content
        ]

        # Test non-dict
        is_valid, error = await manager.validate_context_size([messages[1]])
        assert not is_valid
        assert "not a dictionary" in error

        # Test missing role
        is_valid, error = await manager.validate_context_size([messages[2]])
        assert not is_valid
        assert "missing 'role'" in error

        # Test missing content
        is_valid, error = await manager.validate_context_size([messages[3]])
        assert not is_valid
        assert "missing 'content'" in error

    @pytest.mark.asyncio
    async def test_validate_context_with_token_limit(
        self, manager, mock_context_provider
    ):
        """Test context validation with token count checking."""
        mock_context_provider.get_token_count.return_value = 150000  # Over limit

        messages = [{"role": "user", "content": "Test"}]

        is_valid, error = await manager.validate_context_size(
            messages, mock_context_provider
        )
        assert not is_valid
        assert "Context too large" in error
        assert "150000 tokens" in error

    @pytest.mark.asyncio
    async def test_prepare_messages_for_api(self, manager):
        """Test preparing messages for API consumption."""
        messages = [
            {"role": "user", "content": "Hello", "extra_field": "should be removed"},
            {
                "role": "assistant",
                "content": "Hi",
                "name": "Assistant",
                "tool_calls": [{"id": "123"}],
            },
            {"role": "tool", "content": "Result", "tool_call_id": "123"},
        ]

        prepared = manager.prepare_messages_for_api(messages)

        assert len(prepared) == 3

        # First message should only have role and content
        assert prepared[0] == {"role": "user", "content": "Hello"}

        # Second message should preserve optional fields
        assert prepared[1]["role"] == "assistant"
        assert prepared[1]["content"] == "Hi"
        assert prepared[1]["name"] == "Assistant"
        assert prepared[1]["tool_calls"] == [{"id": "123"}]

        # Tool message should preserve tool_call_id
        assert prepared[2]["role"] == "tool"
        assert prepared[2]["content"] == "Result"
        assert prepared[2]["tool_call_id"] == "123"

    @pytest.mark.asyncio
    async def test_store_without_atomic_support(self, manager):
        """Test storing messages when provider doesn't support atomic operations."""
        provider = MagicMock()
        provider.store_message = MagicMock()
        # No atomic methods

        await manager.store_messages_atomically(
            provider, "Test", "Response", None, None
        )

        # Should still store messages
        assert provider.store_message.call_count == 2
