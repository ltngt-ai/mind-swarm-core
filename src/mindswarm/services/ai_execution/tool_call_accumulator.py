"""
Tool call accumulator for streaming AI responses.

This module implements ToolCallAccumulator which accumulates streaming
tool call chunks from AI providers into complete tool calls.

Key Components:
- ToolCallAccumulator: Accumulates delta chunks into complete tool calls

Usage:
    accumulator = ToolCallAccumulator()
    accumulator.add_chunk(delta_tool_calls)
    complete_calls = accumulator.get_tool_calls()

Dependencies:
- logging
- ToolCall dataclass

"""

from typing import Any, Dict, List

from mindswarm.core.logging import get_logger
from .tool_call import ToolCall

logger = get_logger(__name__)


class ToolCallAccumulator:
    """
    Accumulates streaming tool call chunks into complete tool calls.
    
    Used by AILoop._process_stream() to accumulate delta_tool_call_part chunks
    from streaming AI responses into complete tool call dictionaries.
    
    Returns raw dictionaries by default, or ToolCall objects via get_tool_call_objects().
    """
    
    def __init__(self):
        self.tool_calls: Dict[int, Dict[str, Any]] = {}
        
    def add_chunk(self, delta_tool_calls: List[Dict[str, Any]]) -> None:
        """Add a chunk of tool call data"""
        if not delta_tool_calls:
            return
            
        for tc in delta_tool_calls:
            index = tc.get("index", 0)
            
            if index not in self.tool_calls:
                # First chunk for this tool call
                self.tool_calls[index] = {
                    "id": tc.get("id"),
                    "type": tc.get("type", "function"),
                    "function": {
                        "name": tc.get("function", {}).get("name"),
                        "arguments": ""
                    }
                }
            
            # Accumulate arguments
            if "function" in tc and "arguments" in tc["function"]:
                self.tool_calls[index]["function"]["arguments"] += tc["function"]["arguments"]
    
    def get_tool_calls(self) -> List[Dict[str, Any]]:
        """Get the accumulated tool calls as raw dictionaries"""
        result = []
        for tc in self.tool_calls.values():
            if tc.get("id") and tc.get("function", {}).get("name"):
                result.append(tc)
        return result
    
    def get_tool_call_objects(self) -> List[ToolCall]:
        """
        Get the accumulated tool calls as ToolCall objects.
        Alternative to get_tool_calls() that returns structured objects.
        """
        result = []
        for tc in self.tool_calls.values():
            if tc.get("id") and tc.get("function", {}).get("name"):
                try:
                    result.append(ToolCall.from_api_response(tc))
                except Exception as e:
                    logger.warning(f"Failed to parse tool call: {e}")
                    continue
        return result