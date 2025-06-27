"""
Simple ToolCall dataclass for tool call representation.

This module contains only the essential ToolCall dataclass used by the
tool call accumulator for parsing streaming tool calls from AI providers.
"""

import json
from dataclasses import dataclass
from typing import Any, Dict


@dataclass
class ToolCall:
    """Represents a tool call request from the model"""
    id: str
    name: str
    arguments: Dict[str, Any]
    
    @classmethod
    def from_api_response(cls, tool_call_data: dict) -> "ToolCall":
        """Create from API response format"""
        return cls(
            id=tool_call_data["id"],
            name=tool_call_data["function"]["name"],
            arguments=json.loads(tool_call_data["function"]["arguments"])
        )
    
    def to_dict(self) -> dict:
        """Convert to API format"""
        return {
            "id": self.id,
            "type": "function",
            "function": {
                "name": self.name,
                "arguments": json.dumps(self.arguments)
            }
        }