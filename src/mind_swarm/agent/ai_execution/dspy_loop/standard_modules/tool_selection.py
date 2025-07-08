"""Tool selection modules for composable DSPy pipeline.

These modules handle selecting and configuring tools based on
the reasoning and hints from previous modules.
"""

import json

import dspy

from mind_swarm.core.logging import get_logger

from ..composable_module import ComposableModule
from ..pipeline_state import ModuleType, PipelineState

logger = get_logger(__name__)


class ToolSelectionSignature(dspy.Signature):
    """Signature for selecting tools based on reasoning."""

    reasoning = dspy.InputField(desc="The reasoning about what needs to be done")
    available_tools = dspy.InputField(desc="List of available tools with descriptions")
    conversation_context = dspy.InputField(desc="Recent conversation for context")

    tool_needed = dspy.OutputField(desc="Whether a tool is needed (yes/no)")
    selected_tools = dspy.OutputField(desc="Comma-separated list of tool names to use")
    tool_reasoning = dspy.OutputField(desc="Why these tools were selected")


class ToolArgumentsSignature(dspy.Signature):
    """Signature for determining tool arguments."""

    tool_name = dspy.InputField(desc="Name of the tool")
    tool_description = dspy.InputField(desc="Description of what the tool does")
    tool_parameters = dspy.InputField(desc="Available parameters for the tool")
    context = dspy.InputField(desc="Current context and task")

    arguments = dspy.OutputField(desc="JSON object with tool arguments")
    argument_reasoning = dspy.OutputField(desc="Why these arguments were chosen")


class StandardToolSelector(ComposableModule):
    """Standard tool selection module.

    This module selects tools based on reasoning and formats
    them for execution.
    """

    module_type = ModuleType.TOOL_SELECTOR
    module_id = "standard_tool_selector"
    module_description = "Selects and configures tools based on reasoning"
    priority = 100

    def __init__(self) -> None:
        super().__init__()
        self.tool_selector = dspy.ChainOfThought(ToolSelectionSignature)
        self.argument_selector = dspy.ChainOfThought(ToolArgumentsSignature)

    def should_run(self, state: PipelineState) -> bool:
        """Only run if action is needed and no tools selected yet."""
        return (
            state.extracted_info.get("action_needed", False)
            and not state.has_selected_tools()
        )

    def process(self, state: PipelineState) -> PipelineState:
        """Select and configure tools."""

        # Get all reasoning
        all_reasoning = state.get_all_reasoning()

        # Select tools
        selection_result = self.tool_selector(
            reasoning=all_reasoning,
            available_tools=state.get_available_tools_formatted(),
            conversation_context=state.get_conversation_context(),
        )

        if selection_result.tool_needed.lower() != "yes":
            logger.debug("Tool selector determined no tools needed")
            return state

        # Parse selected tools
        tool_names = [t.strip() for t in selection_result.selected_tools.split(",")]

        # Add tool reasoning
        state.add_reasoning("tool_selection", selection_result.tool_reasoning)

        # Configure each tool
        for tool_name in tool_names:
            # Find the tool
            tool = None
            for available_tool in state.available_tools:
                if available_tool.name == tool_name or available_tool.id == tool_name:
                    tool = available_tool
                    break

            if not tool:
                logger.warning(f"Tool '{tool_name}' not found in available tools")
                continue

            # Determine arguments
            args_result = self.argument_selector(
                tool_name=tool.name,
                tool_description=tool.description,
                tool_parameters=json.dumps(tool.parameters),
                context=state.get_conversation_context() + "\n" + all_reasoning,
            )

            # Parse arguments
            try:
                arguments = json.loads(args_result.arguments)
            except json.JSONDecodeError:
                logger.error(
                    f"Failed to parse arguments for {tool_name}: {args_result.arguments}"
                )
                arguments = {}

            # Add tool call
            state.add_tool_call(
                tool_id=tool.id,
                tool_name=tool.name,
                arguments=arguments,
                reasoning=args_result.argument_reasoning,
            )

        # Record contribution
        state.record_module_contribution(
            self.module_id,
            {
                "tools_selected": len(state.selected_tools),
                "tool_names": [tc.tool_name for tc in state.selected_tools],
            },
        )

        return state


class HintAwareToolSelector(StandardToolSelector):
    """Tool selector that uses hints from other modules.

    This selector prioritizes tools based on hints added by
    pattern matching or other modules.
    """

    module_id = "hint_aware_tool_selector"
    module_description = "Selects tools with awareness of hints from other modules"

    def process(self, state: PipelineState) -> PipelineState:
        """Select tools with hint awareness."""

        # If we have tool hints, add them to reasoning
        if state.tool_selection_hints:
            hint_reasoning = (
                f"Tool hints detected: {', '.join(state.tool_selection_hints)}. "
            )
            hint_reasoning += "These tools should be prioritized if applicable."
            state.add_reasoning("tool_hints", hint_reasoning)

            # Check if any hints match available tools
            matched_hints = []
            for hint in state.tool_selection_hints:
                for tool in state.available_tools:
                    if hint in tool.name.lower() or hint in tool.id.lower():
                        matched_hints.append((hint, tool))

            if matched_hints:
                # Directly add hinted tools
                for hint, tool in matched_hints:
                    # Simple arguments for hinted tools
                    # In a real implementation, you'd want smarter argument generation
                    state.add_tool_call(
                        tool_id=tool.id,
                        tool_name=tool.name,
                        arguments={},
                        reasoning=f"Selected based on hint: {hint}",
                    )

                state.record_module_contribution(
                    self.module_id,
                    {
                        "hint_based_selections": len(matched_hints),
                        "hints_used": [h for h, _ in matched_hints],
                    },
                )

                # If we selected tools from hints, we might be done
                if len(matched_hints) > 0:
                    return state

        # Fall back to standard selection
        return super().process(state)


class PrioritizedToolSelector(ComposableModule):
    """Tool selector with configurable priorities.

    This selector can be configured with tool priorities for
    different scenarios.
    """

    module_type = ModuleType.TOOL_SELECTOR
    module_id = "prioritized_tool_selector"
    module_description = "Selects tools based on configured priorities"
    priority = 90  # Lower than standard selector

    def __init__(self, tool_priorities: dict[str, int] | None = None) -> None:
        super().__init__()
        # Default priorities (higher = more likely to be selected)
        self.tool_priorities = tool_priorities or {
            "send_mail": 10,
            "check_mail": 8,
            "spawn_agent": 7,
            "list_agents": 5,
            "web_search": 5,
        }

        self.prioritized_selector = dspy.Predict(
            "available_tools, tool_priorities, reasoning -> selected_tools, selection_reasoning"
        )

    def should_run(self, state: PipelineState) -> bool:
        """Only run if action needed and no tools selected."""
        return (
            state.extracted_info.get("action_needed", False)
            and not state.has_selected_tools()
        )

    def process(self, state: PipelineState) -> PipelineState:
        """Select tools based on priorities."""

        # Create prioritized tool list
        prioritized_tools = []
        for tool in state.available_tools:
            priority = self.tool_priorities.get(tool.name, 0)
            prioritized_tools.append(
                f"{tool.name} (priority: {priority}): {tool.description}"
            )

        # Sort by priority
        prioritized_tools.sort(
            key=lambda x: int(x.split("priority: ")[1].split(")")[0]), reverse=True
        )

        # Select tools
        result = self.prioritized_selector(
            available_tools="\n".join(prioritized_tools),
            tool_priorities=str(self.tool_priorities),
            reasoning=state.get_all_reasoning(),
        )

        # Parse and add selected tools
        tool_names = [t.strip() for t in result.selected_tools.split(",") if t.strip()]

        for tool_name in tool_names:
            # Find the tool
            for tool in state.available_tools:
                if tool.name == tool_name:
                    state.add_tool_call(
                        tool_id=tool.id,
                        tool_name=tool.name,
                        arguments={},  # Simplified for now
                        reasoning=result.selection_reasoning,
                    )
                    break

        state.record_module_contribution(
            self.module_id,
            {
                "prioritized_selection": True,
                "tools_selected": len(state.selected_tools),
            },
        )

        return state
