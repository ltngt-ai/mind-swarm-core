"""Unit tests for ContinuationHandler."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mind_swarm.services.ai_execution.ai_config import AIExecutionConfig, AgentContext
from mind_swarm.services.ai_execution.continuation_handler import (
    ContinuationHandler,
    MAX_CONTINUATIONS,
)


class TestContinuationHandler:
    """Test ContinuationHandler functionality."""

    @pytest.fixture
    def agent_context(self):
        """Create a test agent context."""
        context: AgentContext = {
            "project_id": "test-project",
            "agent_id": "test-agent",
            "agent_name": "Test Agent",
            "agent_email": "agent@test.com",
            "user_email": "user@test.com",
            "task_id": "test-task",
            "template_vars": {},
        }
        return context

    @pytest.fixture
    def config(self):
        """Create a test AI execution config."""
        return AIExecutionConfig(
            model_id="test-model",
            api_key="test-key",
            temperature=0.7,
            provider="test-provider",
        )

    @pytest.fixture
    def mock_ai_service(self):
        """Create a mock AI service."""
        service = MagicMock()
        service.stream_chat_completion = AsyncMock()
        return service

    @pytest.fixture
    def mock_context_provider(self):
        """Create a mock context provider."""
        provider = MagicMock()
        provider.store_message = MagicMock()
        provider.retrieve_messages = MagicMock(return_value=[])
        provider.set_model_info = MagicMock()
        return provider

    @pytest.fixture
    def handler(self, config, mock_ai_service, agent_context):
        """Create a ContinuationHandler instance."""
        return ContinuationHandler(config, mock_ai_service, agent_context)

    @pytest.mark.asyncio
    async def test_no_continuation_needed(self, handler, mock_context_provider):
        """Test when no continuation is needed (no tool calls)."""
        initial_response = {
            "response": "Direct answer",
            "finish_reason": "stop",  # Not "tool_calls"
        }
        result = {"response": "Direct answer"}

        final_response, final_result = await handler.handle_continuations(
            initial_response,
            result,
            mock_context_provider,
            tools=None,
            response_format=None,
            on_stream_chunk=None,
            timeout=None,
            store_messages=True,
            generation_params={},
        )

        # Should return unchanged since no continuation needed
        assert final_response == initial_response
        assert final_result == result

        # Should not call AI service
        handler.ai_service.stream_chat_completion.assert_not_called()

    @pytest.mark.asyncio
    async def test_single_continuation(self, handler, mock_context_provider):
        """Test single continuation after tool calls."""
        initial_response = {
            "response": "Let me use a tool",
            "finish_reason": "tool_calls",
            "tool_calls": [{"id": "123"}],
            "tool_results": [{"output": "tool result"}],
            "original_user_message": "Test message",
        }
        result = {"response": "Let me use a tool"}

        # Mock the continuation response
        continuation_response = {
            "response": "Based on the tool result, the answer is 42",
            "finish_reason": "stop",
        }

        with patch.object(
            handler,
            "_get_continuation_response",
            AsyncMock(return_value=continuation_response),
        ):
            with patch.object(
                handler.tool_executor, "execute_tool_calls", AsyncMock(return_value=[])
            ):
                with patch.object(
                    handler.state_manager, "update_response_with_state", MagicMock()
                ):
                    with patch.object(
                        handler.message_manager,
                        "store_messages_atomically",
                        AsyncMock(),
                    ) as mock_store:
                        (
                            final_response,
                            final_result,
                        ) = await handler.handle_continuations(
                            initial_response,
                            result,
                            mock_context_provider,
                            tools=None,
                            response_format=None,
                            on_stream_chunk=None,
                            timeout=None,
                            store_messages=True,
                            generation_params={},
                        )

        # Should have the continuation response
        assert (
            final_response["response"] == "Based on the tool result, the answer is 42"
        )
        assert final_response["finish_reason"] == "stop"

        # Should have stored messages
        mock_store.assert_called()

    @pytest.mark.asyncio
    async def test_multiple_continuations(self, handler, mock_context_provider):
        """Test multiple continuations with tool calls."""
        initial_response = {
            "finish_reason": "tool_calls",
            "tool_calls": [{"id": "1"}],
            "original_user_message": "Complex task",
        }
        result = {}

        # Mock responses - first two continue with tools, third stops
        responses = [
            {
                "response": "Need another tool",
                "finish_reason": "tool_calls",
                "tool_calls": [{"id": "2"}],
            },
            {
                "response": "One more tool",
                "finish_reason": "tool_calls",
                "tool_calls": [{"id": "3"}],
            },
            {
                "response": "All done!",
                "finish_reason": "stop",
            },
        ]

        response_iter = iter(responses)

        async def mock_continuation(**kwargs):
            return next(response_iter)

        with patch.object(
            handler, "_get_continuation_response", side_effect=mock_continuation
        ) as mock_get_cont:
            with patch.object(
                handler.tool_executor, "execute_tool_calls", AsyncMock(return_value=[])
            ):
                with patch.object(
                    handler.state_manager, "update_response_with_state", MagicMock()
                ):
                    with patch.object(
                        handler.message_manager,
                        "store_messages_atomically",
                        AsyncMock(),
                    ):
                        (
                            final_response,
                            final_result,
                        ) = await handler.handle_continuations(
                            initial_response,
                            result,
                            mock_context_provider,
                            tools=None,
                            response_format=None,
                            on_stream_chunk=None,
                            timeout=None,
                            store_messages=True,
                            generation_params={},
                        )

        # Should have gone through all continuations
        assert mock_get_cont.call_count == 3
        assert final_response["response"] == "All done!"
        assert final_response["finish_reason"] == "stop"

    @pytest.mark.asyncio
    async def test_max_continuations_limit(self, handler, mock_context_provider):
        """Test hitting maximum continuation limit."""
        initial_response = {
            "finish_reason": "tool_calls",
            "tool_calls": [{"id": "1"}],
        }
        result = {}

        # Mock response that always wants to continue
        always_continue = {
            "response": "Still working...",
            "finish_reason": "tool_calls",
            "tool_calls": [{"id": "x"}],
        }

        # Patch MAX_CONTINUATIONS to a small value for testing
        with patch(
            "mind_swarm.services.ai_execution.continuation_handler.MAX_CONTINUATIONS", 3
        ):
            with patch.object(
                handler,
                "_get_continuation_response",
                AsyncMock(return_value=always_continue),
            ):
                with patch.object(
                    handler.tool_executor,
                    "execute_tool_calls",
                    AsyncMock(return_value=[]),
                ):
                    with patch.object(
                        handler.state_manager, "update_response_with_state", MagicMock()
                    ):
                        with patch.object(
                            handler.message_manager,
                            "store_messages_atomically",
                            AsyncMock(),
                        ):
                            (
                                final_response,
                                final_result,
                            ) = await handler.handle_continuations(
                                initial_response,
                                result,
                                mock_context_provider,
                                tools=None,
                                response_format=None,
                                on_stream_chunk=None,
                                timeout=None,
                                store_messages=True,
                                generation_params={},
                            )

        # Should have error about max continuations
        assert (
            final_result["error"]
            == "FATAL: Reached maximum continuations (3). Agent workflow exceeded limits!"
        )
        assert final_result["finish_reason"] == "error"

    @pytest.mark.asyncio
    async def test_continuation_with_new_tool_calls(
        self, handler, mock_context_provider
    ):
        """Test continuation that makes new tool calls."""
        initial_response = {
            "finish_reason": "tool_calls",
            "tool_calls": [{"id": "1", "function": {"name": "tool1"}}],
            "original_user_message": "Test",
        }
        result = {}

        continuation_response = {
            "response": "Need more info",
            "finish_reason": "tool_calls",
            "tool_calls": [{"id": "2", "function": {"name": "tool2"}}],
        }

        mock_tool_results = [{"output": "tool2 result"}]

        # Need to keep reference to mock outside context manager
        mock_execute_tools = AsyncMock(return_value=mock_tool_results)

        with patch.object(
            handler.tool_executor, "execute_tool_calls", mock_execute_tools
        ):
            with patch.object(
                handler.state_manager, "update_response_with_state", MagicMock()
            ):
                with patch.object(
                    handler.message_manager, "store_messages_atomically", AsyncMock()
                ):
                    with patch.object(
                        handler, "_get_continuation_response"
                    ) as mock_cont_resp:
                        # Need another mock for second continuation
                        second_response = {"response": "Done", "finish_reason": "stop"}
                        mock_cont_resp.side_effect = [
                            continuation_response,
                            second_response,
                        ]

                        await handler.handle_continuations(
                            initial_response,
                            result,
                            mock_context_provider,
                            tools=None,
                            response_format=None,
                            on_stream_chunk=None,
                            timeout=None,
                            store_messages=True,
                            generation_params={},
                        )

        # Should have executed new tool calls
        mock_execute_tools.assert_called_with(
            continuation_response["tool_calls"], timeout=120.0
        )

    @pytest.mark.asyncio
    async def test_continuation_response_method(self, handler, mock_context_provider):
        """Test the _get_continuation_response method."""
        messages = [
            {"role": "user", "content": "Test"},
            {"role": "assistant", "content": "Using tool"},
        ]
        tools = [{"name": "test_tool"}]

        # Mock stream processing
        expected_response = {"response": "Processed", "finish_reason": "stop"}
        with patch.object(
            handler.stream_processor,
            "process_stream",
            AsyncMock(return_value=expected_response),
        ):
            response = await handler._get_continuation_response(
                messages=messages,
                tools=tools,
                response_format=None,
                on_stream_chunk=None,
                context_provider=mock_context_provider,
                timeout=30.0,
                temperature=0.5,
            )

        assert response == expected_response

        # Verify AI service was called with merged params
        handler.ai_service.stream_chat_completion.assert_called_once()
        call_kwargs = handler.ai_service.stream_chat_completion.call_args[1]
        assert call_kwargs["messages"] == messages
        assert call_kwargs["tools"] == tools
        assert call_kwargs["temperature"] == 0.5  # From generation_params

    @pytest.mark.asyncio
    async def test_store_messages_first_continuation(
        self, handler, mock_context_provider
    ):
        """Test message storage on first continuation includes user message."""
        initial_response = {
            "finish_reason": "tool_calls",
            "original_user_message": "Hello AI",
            "response": "Using tools",
        }
        result = {}

        stop_response = {"response": "Done", "finish_reason": "stop"}

        with patch.object(
            handler, "_get_continuation_response", AsyncMock(return_value=stop_response)
        ):
            with patch.object(
                handler.tool_executor, "execute_tool_calls", AsyncMock(return_value=[])
            ):
                with patch.object(
                    handler.state_manager, "update_response_with_state", MagicMock()
                ):
                    with patch.object(
                        handler.message_manager,
                        "store_messages_atomically",
                        AsyncMock(),
                    ) as mock_store:
                        await handler.handle_continuations(
                            initial_response,
                            result,
                            mock_context_provider,
                            tools=None,
                            response_format=None,
                            on_stream_chunk=None,
                            timeout=None,
                            store_messages=True,
                            generation_params={},
                        )

        # First call should include user message
        first_call = mock_store.call_args_list[0]
        assert first_call[0][1] == "Hello AI"  # user_message parameter

    @pytest.mark.asyncio
    async def test_store_messages_later_continuations(
        self, handler, mock_context_provider
    ):
        """Test message storage on later continuations excludes user message."""
        initial_response = {
            "finish_reason": "tool_calls",
            "original_user_message": "Hello AI",
        }
        result = {}

        # Two continuations
        responses = [
            {
                "response": "More tools",
                "finish_reason": "tool_calls",
                "tool_calls": [{"id": "2"}],
            },
            {"response": "Done", "finish_reason": "stop"},
        ]

        with patch.object(
            handler, "_get_continuation_response", AsyncMock(side_effect=responses)
        ):
            with patch.object(
                handler.tool_executor, "execute_tool_calls", AsyncMock(return_value=[])
            ):
                with patch.object(
                    handler.state_manager, "update_response_with_state", MagicMock()
                ):
                    with patch.object(
                        handler.message_manager,
                        "store_messages_atomically",
                        AsyncMock(),
                    ) as mock_store:
                        await handler.handle_continuations(
                            initial_response,
                            result,
                            mock_context_provider,
                            tools=None,
                            response_format=None,
                            on_stream_chunk=None,
                            timeout=None,
                            store_messages=True,
                            generation_params={},
                        )

        # Second call should NOT include user message
        assert mock_store.call_count == 2
        second_call = mock_store.call_args_list[1]
        assert second_call[0][1] is None  # user_message should be None

    @pytest.mark.asyncio
    async def test_context_provider_model_info_reset(
        self, handler, mock_context_provider
    ):
        """Test that model info is reset on context provider for each continuation."""
        initial_response = {
            "finish_reason": "tool_calls",
            "tool_calls": [{"id": "1"}],
        }
        result = {}

        stop_response = {"response": "Done", "finish_reason": "stop"}

        with patch.object(
            handler, "_get_continuation_response", AsyncMock(return_value=stop_response)
        ):
            with patch.object(
                handler.tool_executor, "execute_tool_calls", AsyncMock(return_value=[])
            ):
                with patch.object(
                    handler.state_manager, "update_response_with_state", MagicMock()
                ):
                    with patch.object(
                        handler.message_manager,
                        "store_messages_atomically",
                        AsyncMock(),
                    ):
                        await handler.handle_continuations(
                            initial_response,
                            result,
                            mock_context_provider,
                            tools=None,
                            response_format=None,
                            on_stream_chunk=None,
                            timeout=None,
                            store_messages=True,
                            generation_params={},
                        )

        # Should set model info for continuation
        mock_context_provider.set_model_info.assert_called_with("test-model")
