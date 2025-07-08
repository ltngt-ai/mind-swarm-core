"""DSPy modules for AI loop operations."""

import json
import logging
import re
from typing import Any

import dspy

from .signatures import (
    AgentReasoningSignature,
    ResponseGenerationSignature,
    StateTransitionSignature,
    ToolSelectionSignature,
)

logger = logging.getLogger(__name__)


class AgentReasoningModule(dspy.Module):
    """DSPy module for agent reasoning about actions."""

    def __init__(self) -> None:
        super().__init__()
        self.reason = dspy.ChainOfThought(AgentReasoningSignature)

    def forward(
        self,
        agent_role: str,
        conversation_history: str,
        available_tools: str,
        current_context: str,
    ) -> dspy.Prediction:
        """Reason about what action to take next."""
        return self.reason(
            agent_role=agent_role,
            conversation_history=conversation_history,
            available_tools=available_tools,
            current_context=current_context,
        )


class ToolSelectionModule(dspy.Module):
    """DSPy module for selecting and formatting tool calls."""

    def __init__(self) -> None:
        super().__init__()
        self.select = dspy.ChainOfThought(ToolSelectionSignature)

    def forward(
        self, reasoning: str, available_tools: str, conversation_context: str
    ) -> list[dict[str, Any]]:
        """Select tools and format tool calls."""
        result = self.select(
            reasoning=reasoning,
            available_tools=available_tools,
            conversation_context=conversation_context,
        )

        # Parse the JSON tool calls
        try:
            logger.debug(f"DSPy tool selection result: {result.selected_tools}")

            tool_calls = json.loads(result.selected_tools)
            if not isinstance(tool_calls, list):
                tool_calls = [tool_calls]

            # Format tool calls for Mind-Swarm
            formatted_calls = []
            for i, call in enumerate(tool_calls):
                logger.debug(f"Processing tool call {i}: {call}")
                formatted_calls.append(
                    {
                        "id": f"tool_{i}",
                        "type": "function",
                        "function": {
                            "name": call.get("name", ""),
                            "arguments": json.dumps(call.get("arguments", {})),
                        },
                    }
                )

            return formatted_calls
        except (json.JSONDecodeError, KeyError) as e:
            # Log the error
            logger.error(f"Failed to parse tool selection: {e}")
            logger.error(
                f"Raw result: {result.selected_tools if 'result' in locals() else 'No result'}"
            )

            # Return empty list if parsing fails
            return []


class StateTransitionModule(dspy.Module):
    """DSPy module for determining state transitions."""

    def __init__(self) -> None:
        super().__init__()
        self.transition = dspy.Predict(StateTransitionSignature)

    def forward(
        self,
        current_task: str,
        action_taken: str,
        task_complete: str,
        pending_work: str,
    ) -> str:
        """Determine next agent state."""
        result = self.transition(
            current_task=current_task,
            action_taken=action_taken,
            task_complete=task_complete,
            pending_work=pending_work,
        )

        # Ensure valid state
        state = str(result.next_state).upper()
        if state not in ["CONTINUE", "WAIT_FOR_MAIL"]:
            state = "WAIT_FOR_MAIL"

        return state


class ResponseGenerationModule(dspy.Module):
    """DSPy module for generating agent responses."""

    def __init__(self) -> None:
        super().__init__()
        self.generate = dspy.ChainOfThought(ResponseGenerationSignature)

    def forward(
        self,
        agent_role: str,
        conversation_history: str,
        reasoning: str,
        tool_results: str = "",
    ) -> dspy.Prediction:
        """Generate agent response."""
        return self.generate(
            agent_role=agent_role,
            conversation_history=conversation_history,
            reasoning=reasoning,
            tool_results=tool_results,
        )


class MindSwarmReActModule(dspy.Module):
    """Main ReAct-style module for Mind-Swarm agents using DSPy."""

    def __init__(self) -> None:
        super().__init__()
        self.reasoner = AgentReasoningModule()
        self.tool_selector = ToolSelectionModule()
        self.state_manager = StateTransitionModule()
        self.response_generator = ResponseGenerationModule()

    def forward(
        self,
        agent_role: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        current_context: str = "",
        agent_type: str = "",  # Accept but don't use (for compatibility)
    ) -> dict[str, Any]:
        """Execute one iteration of ReAct loop."""

        # Format conversation history
        conversation_history = self._format_conversation(messages)

        # Format available tools
        available_tools = self._format_tools(tools)

        # Step 1: Reason about the situation
        reasoning_result = self.reasoner(
            agent_role=agent_role,
            conversation_history=conversation_history,
            available_tools=available_tools,
            current_context=current_context,
        )

        # Step 2: Decide on action
        if reasoning_result.action_needed.lower() == "yes":
            # Select and format tool calls
            tool_calls = self.tool_selector(
                reasoning=reasoning_result.reasoning,
                available_tools=available_tools,
                conversation_context=conversation_history,
            )

            if tool_calls:
                return {
                    "type": "tool_calls",
                    "tool_calls": tool_calls,
                    "reasoning": reasoning_result.reasoning,
                }

        # Step 3: Generate response if ready
        if reasoning_result.response_ready.lower() == "yes":
            response_result = self.response_generator(
                agent_role=agent_role,
                conversation_history=conversation_history,
                reasoning=reasoning_result.reasoning,
                tool_results=self._extract_tool_results(messages),
            )

            # Check if response already contains state marker
            state_match = re.search(
                r"~~__ AGENT_STATE: (\w+) __~~", response_result.response
            )
            if state_match:
                # Extract state from response and remove the marker
                state = state_match.group(1)
                clean_response = re.sub(
                    r"\n*~~__ AGENT_STATE: \w+ __~~\s*$", "", response_result.response
                )
            else:
                # Determine state using state manager
                state = self.state_manager(
                    current_task=current_context,
                    action_taken="response_generated",
                    task_complete=response_result.requires_followup.lower() != "yes",
                    pending_work=response_result.requires_followup,
                )
                clean_response = response_result.response

            return {
                "type": "response",
                "content": clean_response,
                "state": state,
                "reasoning": reasoning_result.reasoning,
            }

        # Default: need more information
        return {
            "type": "continue",
            "reasoning": reasoning_result.reasoning,
            "state": "CONTINUE",
        }

    def _format_conversation(self, messages: list[dict[str, Any]]) -> str:
        """Format messages for DSPy processing."""
        formatted = []
        for msg in messages[-10:]:  # Last 10 messages for context
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            if role == "tool":
                formatted.append(f"Tool Result: {content}")
            else:
                formatted.append(f"{role.capitalize()}: {content}")

        return "\n".join(formatted)

    def _format_tools(self, tools: list[dict[str, Any]]) -> str:
        """Format tools for DSPy processing."""
        formatted = []
        for tool in tools:
            # Tools use 'id' field, not 'name'
            name = tool.get("id", tool.get("name", "unknown"))
            desc = tool.get("description", "No description")
            params = tool.get("parameters", {})

            formatted.append(f"- {name}: {desc}")
            if params.get("properties"):
                formatted.append(
                    f"  Parameters: {', '.join(params['properties'].keys())}"
                )

        return "\n".join(formatted)

    def _extract_tool_results(self, messages: list[dict[str, Any]]) -> str:
        """Extract recent tool results from messages."""
        results = []
        for msg in messages[-5:]:
            if msg.get("role") == "tool":
                results.append(msg.get("content", ""))

        return "\n".join(results) if results else "No tool results"
