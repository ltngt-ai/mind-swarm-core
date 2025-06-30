"""Unit tests for StreamProcessor."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from mind_swarm.services.ai_execution.stream_processor import StreamProcessor
from mind_swarm.services.ai_providers.base import AIStreamChunk


class TestStreamProcessor:
    """Test StreamProcessor functionality."""

    @pytest.fixture
    def processor(self):
        """Create a StreamProcessor instance."""
        return StreamProcessor()

    @pytest.mark.asyncio
    async def test_process_stream_basic(self, processor):
        """Test basic stream processing with content."""
        # Create mock stream chunks
        chunks = [
            AIStreamChunk(delta_content="Hello", finish_reason=None),
            AIStreamChunk(delta_content=" world", finish_reason=None),
            AIStreamChunk(delta_content="!", finish_reason="stop"),
        ]

        async def mock_stream():
            for chunk in chunks:
                yield chunk

        result = await processor.process_stream(mock_stream())

        assert result["response"] == "Hello world!"
        assert result["finish_reason"] == "stop"
        assert result["tool_calls"] == []
        assert result["reasoning"] == ""
        assert "error" not in result

    @pytest.mark.asyncio
    async def test_process_stream_with_reasoning(self, processor):
        """Test stream processing with reasoning content."""
        chunks = [
            AIStreamChunk(delta_content="Answer", delta_reasoning="Let me think"),
            AIStreamChunk(delta_content=" here", delta_reasoning=" about this"),
            AIStreamChunk(delta_content="", finish_reason="stop"),
        ]

        async def mock_stream():
            for chunk in chunks:
                yield chunk

        result = await processor.process_stream(mock_stream())

        assert result["response"] == "Answer here"
        assert result["reasoning"] == "Let me think about this"
        assert result["finish_reason"] == "stop"

    @pytest.mark.asyncio
    async def test_process_stream_with_tool_calls(self, processor):
        """Test stream processing with tool calls."""
        chunks = [
            AIStreamChunk(
                delta_tool_call_part=[
                    {
                        "index": 0,
                        "id": "call_123",
                        "function": {
                            "name": "test_tool",
                            "arguments": '{"arg": "value"}',
                        },
                    }
                ]
            ),
            AIStreamChunk(delta_content="Done", finish_reason="tool_calls"),
        ]

        async def mock_stream():
            for chunk in chunks:
                yield chunk

        result = await processor.process_stream(mock_stream())

        assert result["response"] == "Done"
        assert result["finish_reason"] == "tool_calls"
        assert len(result["tool_calls"]) == 1
        assert result["tool_calls"][0]["id"] == "call_123"
        assert result["tool_calls"][0]["function"]["name"] == "test_tool"

    @pytest.mark.asyncio
    async def test_process_stream_with_callback(self, processor):
        """Test stream processing with chunk callback."""
        chunks = [
            AIStreamChunk(delta_content="Hello"),
            AIStreamChunk(delta_content=" world"),
        ]

        collected_chunks = []

        def on_chunk(content):
            collected_chunks.append(content)

        async def mock_stream():
            for chunk in chunks:
                yield chunk

        await processor.process_stream(mock_stream(), on_stream_chunk=on_chunk)

        assert collected_chunks == ["Hello", " world"]

    @pytest.mark.asyncio
    async def test_process_stream_with_error(self, processor):
        """Test stream processing error handling."""

        async def mock_stream():
            yield AIStreamChunk(delta_content="Start")
            raise ValueError("Stream error")

        result = await processor.process_stream(mock_stream())

        assert result["response"] == "Start"
        assert result["finish_reason"] == "error"
        assert result["error"] == "Stream error"
        assert result["tool_calls"] == []

    @pytest.mark.asyncio
    async def test_process_stream_empty(self, processor):
        """Test processing empty stream."""

        async def mock_stream():
            # Empty generator
            return
            yield  # Make it a generator

        result = await processor.process_stream(mock_stream())

        assert result["response"] == ""
        assert result["finish_reason"] == "stop"
        assert result["tool_calls"] == []

    @pytest.mark.asyncio
    async def test_postprocess_json_response(self, processor):
        """Test postprocessing of JSON responses with markdown wrappers."""
        chunks = [
            AIStreamChunk(
                delta_content='```json\n{"key": "value"}\n```', finish_reason="stop"
            ),
        ]

        async def mock_stream():
            for chunk in chunks:
                yield chunk

        response_format = {"type": "json_object"}
        result = await processor.process_stream(
            mock_stream(), response_format=response_format
        )

        assert result["response"] == '{"key": "value"}'

    @pytest.mark.asyncio
    async def test_postprocess_json_inline(self, processor):
        """Test postprocessing of inline markdown wrapped JSON."""
        chunks = [
            AIStreamChunk(delta_content='```{"inline": true}```', finish_reason="stop"),
        ]

        async def mock_stream():
            for chunk in chunks:
                yield chunk

        response_format = {"type": "json_object"}
        result = await processor.process_stream(
            mock_stream(), response_format=response_format
        )

        assert result["response"] == '{"inline": true}'

    @pytest.mark.asyncio
    async def test_callback_error_handling(self, processor):
        """Test that callback errors don't break stream processing."""
        chunks = [
            AIStreamChunk(delta_content="Hello"),
            AIStreamChunk(delta_content=" world", finish_reason="stop"),
        ]

        def bad_callback(content):
            raise RuntimeError("Callback failed")

        async def mock_stream():
            for chunk in chunks:
                yield chunk

        # Should not raise, just log warning
        result = await processor.process_stream(
            mock_stream(), on_stream_chunk=bad_callback
        )

        assert result["response"] == "Hello world"
        assert result["finish_reason"] == "stop"

    @pytest.mark.asyncio
    async def test_unexpected_chunk_type(self, processor):
        """Test handling of unexpected chunk types."""

        async def mock_stream():
            yield {"not": "a proper chunk"}  # Wrong type
            yield AIStreamChunk(delta_content="Valid", finish_reason="stop")

        result = await processor.process_stream(mock_stream())

        # Current implementation returns error when encountering bad chunk
        assert result["finish_reason"] == "error"
        assert "error" in result
        assert "'dict' object has no attribute 'delta_content'" in result["error"]
