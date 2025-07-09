"""Pipeline state for composable DSPy modules.

This module defines the shared state object that flows through
the DSPy pipeline, allowing modules to read and modify data
as it passes through.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class ModuleType(Enum):
    """Types of modules in the composable pipeline."""

    ANALYZER = "analyzer"  # Extract information from inputs
    REASONER = "reasoner"  # Add reasoning and context
    PLANNER = "planner"  # Create action plans
    TOOL_SELECTOR = "tool_selector"  # Select and configure tools
    EXECUTOR = "executor"  # Execute actions
    GENERATOR = "generator"  # Generate responses
    VALIDATOR = "validator"  # Validate outputs
    TRANSFORMER = "transformer"  # Transform data between stages


@dataclass
class Message:
    """Represents a message in conversation history."""

    role: str
    content: str
    tool_calls: list[dict[str, Any]] | None = None
    tool_call_id: str | None = None
    name: str | None = None


@dataclass
class Tool:
    """Represents an available tool."""

    id: str
    name: str
    description: str
    parameters: dict[str, Any]

    @classmethod
    def from_dict(cls, tool_dict: dict[str, Any]) -> "Tool":
        """Create Tool from dictionary (handles OpenAI format)."""
        # Handle OpenAI function format
        if "function" in tool_dict:
            func = tool_dict["function"]
            return cls(
                id=func.get("name", tool_dict.get("id", "unknown")),
                name=func.get("name", "unknown"),
                description=func.get("description", ""),
                parameters=func.get("parameters", {}),
            )
        # Handle direct format
        return cls(
            id=tool_dict.get("id", tool_dict.get("name", "unknown")),
            name=tool_dict.get("name", tool_dict.get("id", "unknown")),
            description=tool_dict.get("description", ""),
            parameters=tool_dict.get("parameters", {}),
        )


@dataclass
class ToolCall:
    """Represents a tool call to be made."""

    tool_id: str
    tool_name: str
    arguments: dict[str, Any]
    reasoning: str | None = None

    def to_openai_format(self) -> dict[str, Any]:
        """Convert to OpenAI tool call format."""
        import json

        return {
            "id": f"call_{id(self)}",  # Generate unique ID
            "type": "function",
            "function": {
                "name": self.tool_name,
                "arguments": json.dumps(self.arguments),
            },
        }


@dataclass
class PipelineState:
    """State object that flows through the DSPy pipeline.

    This object contains all the data that modules need to process
    and can be extended by modules as they execute.
    """

    # Input data
    input_message: str
    conversation_history: list[Message]
    available_tools: list[Tool]
    agent_context: dict[str, Any]

    # Agent identification
    agent_type: str = "unknown"
    agent_id: str = "unknown"
    agent_role: str = "You are a helpful assistant"

    # Processing state - modules add to these
    reasoning_context: dict[str, Any] = field(default_factory=dict)
    extracted_info: dict[str, Any] = field(default_factory=dict)
    tool_selection_hints: list[str] = field(default_factory=list)
    planning_notes: list[str] = field(default_factory=list)
    validation_results: dict[str, Any] = field(default_factory=dict)

    # Output data
    selected_tools: list[ToolCall] = field(default_factory=list)
    response: str | None = None
    next_state: str = "CONTINUE"
    final_reasoning: str | None = None

    # Metadata for training and debugging
    module_contributions: dict[str, Any] = field(default_factory=dict)
    module_timings: dict[str, float] = field(default_factory=dict)
    error_messages: list[str] = field(default_factory=list)

    # Pipeline control
    should_stop: bool = False
    stop_reason: str | None = None
    iteration: int = 1  # Track which iteration we're on

    def add_reasoning(self, key: str, reasoning: str) -> None:
        """Add reasoning context."""
        self.reasoning_context[key] = reasoning

    def add_extracted_info(self, key: str, value: Any) -> None:
        """Add extracted information."""
        self.extracted_info[key] = value

    def add_tool_hint(self, hint: str) -> None:
        """Add a tool selection hint."""
        if hint not in self.tool_selection_hints:
            self.tool_selection_hints.append(hint)

    def add_planning_note(self, note: str) -> None:
        """Add a planning note."""
        self.planning_notes.append(note)

    def record_module_contribution(
        self, module_name: str, contribution: dict[str, Any]
    ) -> None:
        """Record what a module contributed to the pipeline."""
        self.module_contributions[module_name] = contribution

    def set_response(self, response: str, state: str = "WAIT_FOR_MAIL") -> None:
        """Set the final response and state."""
        self.response = response
        self.next_state = state

    def add_tool_call(
        self,
        tool_id: str,
        tool_name: str,
        arguments: dict[str, Any],
        reasoning: str | None = None,
    ) -> None:
        """Add a tool call to be made."""
        self.selected_tools.append(
            ToolCall(
                tool_id=tool_id,
                tool_name=tool_name,
                arguments=arguments,
                reasoning=reasoning,
            )
        )

    def get_conversation_context(self, max_messages: int = 10) -> str:
        """Get formatted conversation history."""
        formatted = []
        for msg in self.conversation_history[-max_messages:]:
            role = msg.role.capitalize()
            content = msg.content
            if msg.role == "tool":
                formatted.append(f"Tool Result: {content}")
            else:
                formatted.append(f"{role}: {content}")
        return "\n".join(formatted)

    def get_available_tools_formatted(self) -> str:
        """Get formatted list of available tools."""
        formatted = []
        for tool in self.available_tools:
            formatted.append(f"- {tool.name}: {tool.description}")
            if tool.parameters.get("properties"):
                params = ", ".join(tool.parameters["properties"].keys())
                formatted.append(f"  Parameters: {params}")
        return "\n".join(formatted)

    def has_selected_tools(self) -> bool:
        """Check if any tools have been selected."""
        return len(self.selected_tools) > 0

    def has_response(self) -> bool:
        """Check if a response has been generated."""
        return self.response is not None

    def get_all_reasoning(self) -> str:
        """Get all reasoning as a formatted string."""
        reasoning_parts = []
        for key, value in self.reasoning_context.items():
            reasoning_parts.append(f"{key}: {value}")
        if self.planning_notes:
            reasoning_parts.append(f"Planning: {'; '.join(self.planning_notes)}")
        return "\n".join(reasoning_parts)
