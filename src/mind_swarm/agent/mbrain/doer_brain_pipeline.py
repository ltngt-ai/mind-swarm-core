"""Doer Brain Pipeline for M-Brain agents.

This pipeline specializes in task execution using curated context
from the knowledge brain and available tools.
"""


import dspy

from mind_swarm.agent.ai_execution.dspy_loop import (
    ComposableModule,
    DSPyPipeline,
    ModuleType,
    PipelineState,
    ToolCall,
)
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class TaskAnalysisSignature(dspy.Signature):
    """Analyze task with curated context."""

    task: str = dspy.InputField(desc="The task to execute")
    curated_context: str = dspy.InputField(desc="Curated context from knowledge brain")
    execution_hints: str = dspy.InputField(desc="Execution hints from knowledge brain")
    priority_tools: str = dspy.InputField(desc="Priority tools suggested")

    task_breakdown: str = dspy.OutputField(desc="Step-by-step breakdown of the task")
    immediate_action: str = dspy.OutputField(desc="The immediate action to take")
    needs_tools: str = dspy.OutputField(desc="yes or no - whether tools are needed")


class FocusedToolSelectionSignature(dspy.Signature):
    """Select tools based on curated context and priority hints."""

    immediate_action: str = dspy.InputField(desc="The immediate action to take")
    priority_tools: str = dspy.InputField(desc="Priority tools from knowledge brain")
    available_tools: str = dspy.InputField(desc="All available tools with descriptions")

    selected_tools: str = dspy.OutputField(
        desc="Comma-separated list of tool names to use"
    )
    tool_usage_plan: str = dspy.OutputField(desc="How to use each tool")


class FocusedResponseSignature(dspy.Signature):
    """Generate response using curated context."""

    task: str = dspy.InputField(desc="The original task")
    curated_context: str = dspy.InputField(desc="Curated context from knowledge brain")
    task_breakdown: str = dspy.InputField(desc="Task breakdown")
    tool_results: str = dspy.InputField(desc="Results from tool execution if any")

    response: str = dspy.OutputField(desc="Final response to the task")
    confidence: str = dspy.OutputField(
        desc="high, medium, or low confidence in response"
    )
    needs_more_info: str = dspy.OutputField(
        desc="yes or no - whether more info is needed"
    )


class TaskAnalysisModule(ComposableModule):
    """Analyze task with curated context."""

    module_id = "task_analysis"
    module_type = ModuleType.REASONER
    module_description = "Analyze task with curated context"
    priority = 100

    def __init__(self):
        super().__init__()
        self.analyzer = dspy.ChainOfThought(TaskAnalysisSignature)

    def process(self, state: PipelineState) -> PipelineState:
        """Analyze the task."""
        logger.debug("Analyzing task with curated context")

        # Get curated context from state
        curated_context = state.extracted_info.get("curated_context", "")
        execution_hints = state.extracted_info.get("execution_hints", "")
        priority_tools = state.extracted_info.get("priority_tools", "")

        # Analyze
        result = self.analyzer(
            task=state.input_message,
            curated_context=curated_context,
            execution_hints=execution_hints,
            priority_tools=priority_tools,
        )

        # Store results
        state.reasoning_context["task_breakdown"] = result.task_breakdown
        state.reasoning_context["immediate_action"] = result.immediate_action
        # Handle DSPy sometimes concatenating response without space
        needs_tools_str = result.needs_tools.lower().strip()
        if needs_tools_str.startswith("yes"):
            state.extracted_info["action_needed"] = True
        else:
            state.extracted_info["action_needed"] = needs_tools_str == "yes"

        logger.debug(f"Task analysis: {result.immediate_action[:100]}...")
        logger.debug(
            f"Needs tools: {result.needs_tools} -> action_needed: {state.extracted_info['action_needed']}"
        )

        return state


class FocusedToolSelectionModule(ComposableModule):
    """Select tools based on curated context."""

    module_id = "focused_tool_selection"
    module_type = ModuleType.TOOL_SELECTOR
    module_description = "Select tools with focus"
    priority = 100

    def __init__(self):
        super().__init__()
        self.selector = dspy.ChainOfThought(FocusedToolSelectionSignature)

    def should_run(self, state: PipelineState) -> bool:
        """Only run if action is needed."""
        action_needed = state.extracted_info.get("action_needed", False)
        logger.debug(
            f"FocusedToolSelectionModule.should_run: action_needed={action_needed}"
        )
        return action_needed

    def process(self, state: PipelineState) -> PipelineState:
        """Select tools."""
        logger.debug("Selecting tools with curated context")
        logger.debug(f"Available tools type: {type(state.available_tools)}")
        logger.debug(f"Available tools: {state.available_tools}")

        # Format available tools (always a list from pipeline)
        if isinstance(state.available_tools, list):
            tool_lines = []
            for tool in state.available_tools:
                # Handle both Tool objects and dict format
                if hasattr(tool, "name") and hasattr(tool, "description"):
                    # Tool object
                    tool_lines.append(f"{tool.name}: {tool.description}")
                elif isinstance(tool, dict):
                    # Dictionary format
                    name = tool.get("name", "unknown")
                    desc = tool.get("description", "No description")
                    tool_lines.append(f"{name}: {desc}")
            tools_str = "\n".join(tool_lines)
        else:
            tools_str = "No tools available"

        # Select tools
        result = self.selector(
            immediate_action=state.reasoning_context.get("immediate_action", ""),
            priority_tools=state.extracted_info.get("priority_tools", ""),
            available_tools=tools_str,
        )

        # Create tool calls
        tool_names = [
            name.strip() for name in result.selected_tools.split(",") if name.strip()
        ]

        for tool_name in tool_names:
            tool = None
            # available_tools is always a list of Tool objects from the pipeline
            if isinstance(state.available_tools, list):
                # Find tool by name in list
                for t in state.available_tools:
                    # Handle both Tool objects and dict format
                    if hasattr(t, "name"):
                        # Tool object
                        if t.name == tool_name:
                            tool = t
                            break
                    elif isinstance(t, dict) and t.get("name") == tool_name:
                        # Dictionary format
                        tool = t
                        break

            if tool:
                # Create a tool call
                # Note: In real implementation, we'd parse arguments from the plan
                import uuid

                tool_call = ToolCall(
                    tool_id=f"call_{uuid.uuid4().hex[:8]}",
                    tool_name=tool_name,
                    arguments={},  # Would be filled based on tool usage plan
                )
                state.selected_tools.append(tool_call)

        # Add usage plan as a hint
        if hasattr(result, "tool_usage_plan") and result.tool_usage_plan:
            state.tool_selection_hints.append(f"Usage plan: {result.tool_usage_plan}")

        logger.debug(f"Selected tools: {tool_names}")
        logger.debug(f"Tool calls created: {len(state.selected_tools)}")

        return state


class FocusedResponseModule(ComposableModule):
    """Generate response using curated context."""

    module_id = "focused_response"
    module_type = ModuleType.GENERATOR
    module_description = "Generate focused response"
    priority = 100

    def __init__(self):
        super().__init__()
        self.responder = dspy.ChainOfThought(FocusedResponseSignature)

    def should_run(self, state: PipelineState) -> bool:
        """Run when we're ready to respond."""
        # Don't run if we need tools and haven't selected them yet
        if (
            state.extracted_info.get("action_needed", False)
            and not state.has_selected_tools()
        ):
            return False
        # Do run if we have tool results or don't need tools
        return (
            state.extracted_info.get("response_ready", True)
            and not state.has_selected_tools()
        )

    def process(self, state: PipelineState) -> PipelineState:
        """Generate response."""
        logger.debug("Generating focused response")

        # Gather tool results if any
        tool_results = ""
        for msg in state.conversation_history:
            if msg.role == "tool":
                tool_results += f"\nTool {msg.name}: {msg.content}"

        # Generate response
        result = self.responder(
            task=state.input_message,
            curated_context=state.extracted_info.get("curated_context", ""),
            task_breakdown=state.reasoning_context.get("task_breakdown", ""),
            tool_results=tool_results,
        )

        # Set response
        state.response = result.response
        state.extracted_info["confidence"] = result.confidence
        state.extracted_info["needs_more_info"] = (
            result.needs_more_info.lower() == "yes"
        )

        logger.debug(f"Generated response with {result.confidence} confidence")

        return state


class MoreInfoRequestModule(ComposableModule):
    """Request more information from knowledge brain if needed."""

    module_id = "more_info_request"
    module_type = ModuleType.GENERATOR
    module_description = "Request more info if needed"
    priority = 90

    def __init__(self):
        super().__init__()

    def should_run(self, state: PipelineState) -> bool:
        """Run if we need more info."""
        return state.extracted_info.get("needs_more_info", False)

    def process(self, state: PipelineState) -> PipelineState:
        """Create info request."""
        logger.debug("Requesting more information")

        # Create a special response that signals need for more info
        state.response = f"NEED_MORE_INFO: Looking for information about {state.reasoning_context.get('immediate_action', 'the task')}"
        state.stop_reason = "needs_more_info"
        state.should_stop = True

        return state


def create_doer_brain_pipeline() -> DSPyPipeline:
    """Create a pipeline for the doer brain."""
    pipeline = DSPyPipeline()

    # Add modules in execution order
    pipeline.add_modules(
        [
            TaskAnalysisModule(),
            FocusedToolSelectionModule(),
            FocusedResponseModule(),
            MoreInfoRequestModule(),
        ]
    )

    return pipeline
