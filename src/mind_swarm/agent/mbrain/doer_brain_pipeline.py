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
    available_tools: str = dspy.InputField(desc="List of available tool names")
    static_memory: str = dspy.InputField(
        desc="Static knowledge about your role and execution principles"
    )

    task_breakdown: str = dspy.OutputField(desc="Step-by-step breakdown of the task")
    immediate_action: str = dspy.OutputField(desc="The immediate action to take")
    needs_tools: str = dspy.OutputField(
        desc="yes or no - whether tools are needed. IMPORTANT: If the task contains action verbs like 'send', 'create', 'delete', 'list', 'search', 'update', etc., tools ARE needed. You cannot simulate these actions - you MUST use the actual tools."
    )


class FocusedToolSelectionSignature(dspy.Signature):
    """Select tools based on curated context and priority hints."""

    immediate_action: str = dspy.InputField(desc="The immediate action to take")
    priority_tools: str = dspy.InputField(desc="Priority tools from knowledge brain")
    available_tools: str = dspy.InputField(desc="All available tools with descriptions")
    task_context: str = dspy.InputField(
        desc="Full task context including any relevant data"
    )
    iteration_history: str = dspy.InputField(
        desc="Previous tool executions and their results"
    )

    selected_tools: str = dspy.OutputField(
        desc="Comma-separated list of tool names to use"
    )
    tool_usage_plan: str = dspy.OutputField(desc="How to use each tool")
    tool_arguments: str = dspy.OutputField(
        desc='JSON object mapping tool names to their arguments. Example: {"send_mail": {"to": "...", "subject": "...", "body": "..."}, "list_projects": {}}'
    )


class FocusedResponseSignature(dspy.Signature):
    """Generate response or determine if more work is needed."""

    task: str = dspy.InputField(desc="The original task")
    curated_context: str = dspy.InputField(desc="Curated context from knowledge brain")
    task_breakdown: str = dspy.InputField(desc="Task breakdown")
    tool_results: str = dspy.InputField(desc="Results from tool execution if any")
    iteration: str = dspy.InputField(
        desc="Current iteration number and what has been done"
    )
    static_memory: str = dspy.InputField(
        desc="Static knowledge about Mind-Swarm concepts and your tools"
    )

    task_complete: str = dspy.OutputField(
        desc="yes or no - whether the task has been fully completed. IMPORTANT: If the task requires an action (send, create, delete, etc.) and no tools were used, the task is NOT complete. You cannot simulate actions - you must use actual tools."
    )
    response: str = dspy.OutputField(
        desc="Final response to the task or explanation of next steps needed"
    )
    confidence: str = dspy.OutputField(
        desc="high, medium, or low confidence in response"
    )


class TaskAnalysisModule(ComposableModule):
    """Analyze task with curated context."""

    module_id = "task_analysis"
    module_type = ModuleType.REASONER
    module_description = "Analyze task with curated context"
    priority = 100

    def __init__(self) -> None:
        super().__init__()
        self.analyzer = dspy.ChainOfThought(TaskAnalysisSignature)

    def should_run(self, state: PipelineState) -> bool:
        """Run to analyze or re-analyze the task."""
        # Always run - the module will handle iteration-specific logic
        return True

    def process(self, state: PipelineState) -> PipelineState:
        """Analyze the task."""
        logger.debug(
            f"Analyzing task with curated context (iteration {state.iteration})"
        )

        # Get curated context from state or agent context
        # Check agent_context first (from knowledge brain via coordinator)
        curated_context = state.agent_context.get(
            "curated_context", state.extracted_info.get("curated_context", "")
        )
        execution_hints = state.agent_context.get(
            "execution_hints", state.extracted_info.get("execution_hints", "")
        )
        priority_tools = state.agent_context.get(
            "priority_tools", state.extracted_info.get("priority_tools", "")
        )

        # Get available tool names
        available_tool_names = []
        for tool in state.available_tools:
            if hasattr(tool, "name"):
                available_tool_names.append(tool.name)
            elif isinstance(tool, dict):
                available_tool_names.append(tool.get("name", "unknown"))
        available_tools_str = ", ".join(available_tool_names)

        # Store in extracted_info for other modules
        if curated_context and "curated_context" not in state.extracted_info:
            state.extracted_info["curated_context"] = curated_context
        if execution_hints and "execution_hints" not in state.extracted_info:
            state.extracted_info["execution_hints"] = execution_hints
        if priority_tools and "priority_tools" not in state.extracted_info:
            state.extracted_info["priority_tools"] = priority_tools

        # Get the original task - preserve it for subsequent iterations
        task = state.extracted_info.get("original_task", state.input_message)
        if task and "original_task" not in state.extracted_info:
            state.extracted_info["original_task"] = task

        # For iteration 2+, add context about what has happened
        if state.iteration > 1:
            # Build iteration context
            iteration_context = f"\n\n[Iteration {state.iteration}]"

            # Add tool execution history
            tool_history = []
            for msg in state.conversation_history:
                if msg.role == "tool":
                    tool_history.append(f"- {msg.name}: {msg.content[:200]}...")

            if tool_history:
                iteration_context += "\nPrevious tool executions:\n" + "\n".join(
                    tool_history
                )

            # Add previous reasoning if available
            if "task_breakdown" in state.reasoning_context:
                iteration_context += f"\nPrevious analysis: {state.reasoning_context['task_breakdown'][:200]}..."

            # Update task with iteration context
            task = task + iteration_context

            # Update curated context with tool results
            if tool_history:
                curated_context += (
                    f"\n\nTool results from iteration {state.iteration - 1}:\n"
                    + "\n".join(tool_history)
                )

        # Get pre-formatted static memory string
        static_memory_str = state.agent_context.get("static_memory_content", "")

        # Analyze
        result = self.analyzer(
            task=task,
            curated_context=curated_context,
            execution_hints=execution_hints,
            priority_tools=priority_tools,
            available_tools=available_tools_str,
            static_memory=static_memory_str,
        )

        # Store results (overwrite previous iteration's results)
        state.reasoning_context["task_breakdown"] = result.task_breakdown
        state.reasoning_context["immediate_action"] = result.immediate_action
        state.reasoning_context[
            f"task_breakdown_iter_{state.iteration}"
        ] = result.task_breakdown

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

    def __init__(self) -> None:
        super().__init__()
        self.selector = dspy.ChainOfThought(FocusedToolSelectionSignature)

    def should_run(self, state: PipelineState) -> bool:
        """Only run if action is needed."""
        action_needed = state.extracted_info.get("action_needed", False)
        logger.debug(
            f"FocusedToolSelectionModule.should_run: action_needed={action_needed} (iteration {state.iteration})"
        )
        return bool(action_needed)

    def process(self, state: PipelineState) -> PipelineState:
        """Select tools."""
        logger.debug("Selecting tools with curated context")
        logger.debug(f"Available tools type: {type(state.available_tools)}")
        logger.debug(f"Available tools: {state.available_tools}")

        # Format available tools (always a list from pipeline)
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
        tools_str = "\n".join(tool_lines) if tool_lines else "No tools available"

        # Build task context
        task_context = state.extracted_info.get("original_task", state.input_message)
        if state.extracted_info.get("curated_context"):
            task_context += (
                f"\n\nCurated Context:\n{state.extracted_info['curated_context']}"
            )

        # Build iteration history
        iteration_history = ""
        for msg in state.conversation_history:
            if msg.role == "tool":
                iteration_history += f"\n{msg.name}: {msg.content}"

        # Select tools with enhanced context
        result = self.selector(
            immediate_action=state.reasoning_context.get("immediate_action", ""),
            priority_tools=state.extracted_info.get("priority_tools", ""),
            available_tools=tools_str,
            task_context=task_context,
            iteration_history=iteration_history,
        )

        # Parse tool arguments if provided
        tool_arguments = {}
        if hasattr(result, "tool_arguments") and result.tool_arguments:
            try:
                import json

                tool_arguments = json.loads(result.tool_arguments)
                logger.debug(f"Parsed tool arguments: {tool_arguments}")
            except json.JSONDecodeError:
                logger.warning(
                    f"Failed to parse tool arguments: {result.tool_arguments}"
                )

        # Create tool calls
        tool_names = [
            name.strip() for name in result.selected_tools.split(",") if name.strip()
        ]

        for tool_name in tool_names:
            # Find tool by name in list
            found_tool = None
            for t in state.available_tools:
                # Handle both Tool objects and dict format
                if hasattr(t, "name"):
                    # Tool object
                    if t.name == tool_name:
                        found_tool = t
                        break
                elif isinstance(t, dict) and t.get("name") == tool_name:
                    # Dictionary format
                    found_tool = t
                    break

            if found_tool:
                # Create a tool call
                import uuid

                # Get arguments from the parsed tool_arguments
                arguments = tool_arguments.get(tool_name, {})

                logger.debug(
                    f"Creating tool call for {tool_name} with arguments: {arguments}"
                )

                tool_call = ToolCall(
                    tool_id=f"call_{uuid.uuid4().hex[:8]}",
                    tool_name=tool_name,
                    arguments=arguments,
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

    def __init__(self) -> None:
        super().__init__()
        self.responder = dspy.ChainOfThought(FocusedResponseSignature)

    def should_run(self, state: PipelineState) -> bool:
        """Always run to make the final decision about task completion."""
        # Always run if we don't have a response yet
        # The response module has the final say on whether to continue or stop
        return not state.has_response()

    def process(self, state: PipelineState) -> PipelineState:
        """Generate response."""
        logger.debug(f"Generating focused response (iteration {state.iteration})")

        # Gather tool results if any
        tool_results = ""
        for msg in state.conversation_history:
            if msg.role == "tool":
                tool_results += f"\nTool {msg.name}: {msg.content}"

        # Get the original task
        task = state.extracted_info.get("original_task", state.input_message)

        # Add iteration context if we're in a later iteration
        if state.iteration > 1:
            task += f"\n\n[Iteration {state.iteration}] Generating final response after tool executions."

        # Get pre-formatted static memory string
        static_memory_str = state.agent_context.get("static_memory_content", "")

        # Generate response
        result = self.responder(
            task=task,
            curated_context=state.extracted_info.get("curated_context", ""),
            task_breakdown=state.reasoning_context.get("task_breakdown", ""),
            tool_results=tool_results,
            iteration=f"Iteration {state.iteration}: {len([m for m in state.conversation_history if m.role == 'tool'])} tools executed",
            static_memory=static_memory_str,
        )

        # Check if task is complete
        task_complete = result.task_complete.lower().strip() == "yes"

        if task_complete:
            # Task is done - set final response and stop
            state.response = result.response
            state.should_stop = True
            state.stop_reason = "Task completed successfully"
            logger.debug(f"Task marked as complete with {result.confidence} confidence")
        else:
            # Task needs more work - continue to next iteration
            state.response = None  # Clear any response to continue
            state.extracted_info["action_needed"] = True  # Override task analysis
            logger.debug(f"Task needs more work: {result.response}")

        state.extracted_info["confidence"] = result.confidence

        return state


class MoreInfoRequestModule(ComposableModule):
    """Request more information from knowledge brain if needed."""

    module_id = "more_info_request"
    module_type = ModuleType.GENERATOR
    module_description = "Request more info if needed"
    priority = 90

    def __init__(self) -> None:
        super().__init__()

    def should_run(self, state: PipelineState) -> bool:
        """Run if we need more info."""
        return bool(state.extracted_info.get("needs_more_info", False))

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
    # 1. Analyze what needs to be done
    # 2. Select tools if needed
    # 3. Make final decision about completion (always runs)
    # 4. Request more info if needed (fallback)
    pipeline.add_modules(
        [
            TaskAnalysisModule(),
            FocusedToolSelectionModule(),
            FocusedResponseModule(),  # Always runs to make final decision
            MoreInfoRequestModule(),
        ]
    )

    return pipeline
