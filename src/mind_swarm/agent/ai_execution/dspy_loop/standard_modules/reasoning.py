"""Core reasoning module for composable DSPy pipeline.

This module implements the reasoning phase of the ReAct pattern,
analyzing the current situation and determining what actions are needed.
"""


import dspy

from mind_swarm.core.logging import get_logger

from ..composable_module import ComposableModule
from ..pipeline_state import ModuleType, PipelineState

logger = get_logger(__name__)


class AgentReasoningSignature(dspy.Signature):
    """Signature for agent reasoning about the current situation."""

    agent_role = dspy.InputField(desc="The role/purpose of this agent")
    conversation_history = dspy.InputField(desc="Recent conversation history")
    available_tools = dspy.InputField(
        desc="List of available tools and their descriptions"
    )
    current_context = dspy.InputField(desc="Current task or context")

    reasoning = dspy.OutputField(desc="Step-by-step reasoning about the situation")
    action_needed = dspy.OutputField(
        desc="Whether an action/tool use is needed (yes/no)"
    )
    response_ready = dspy.OutputField(
        desc="Whether we're ready to generate a response (yes/no)"
    )
    next_step = dspy.OutputField(desc="What should be done next")


class CoreReasoningModule(ComposableModule):
    """Core reasoning module that analyzes situations and plans actions.

    This module implements the 'Reasoning' part of ReAct, determining
    what needs to be done based on the current context.
    """

    module_type = ModuleType.REASONER
    module_id = "core_reasoning"
    module_description = "Analyzes situation and determines next actions"
    priority = 100  # High priority - runs early

    def __init__(self) -> None:
        super().__init__()
        self.reasoner = dspy.ChainOfThought(AgentReasoningSignature)

    def process(self, state: PipelineState) -> PipelineState:
        """Analyze the situation and determine what to do."""

        # Get formatted inputs
        conversation = state.get_conversation_context()
        tools = state.get_available_tools_formatted()

        # Perform reasoning
        result = self.reasoner(
            agent_role=state.agent_role,
            conversation_history=conversation,
            available_tools=tools,
            current_context=state.agent_context.get(
                "current_task", "Process user request"
            ),
        )

        # Store reasoning in state
        state.add_reasoning("core_reasoning", result.reasoning)
        state.add_reasoning("next_step", result.next_step)

        # Add extracted information
        state.add_extracted_info("action_needed", result.action_needed.lower() == "yes")
        state.add_extracted_info(
            "response_ready", result.response_ready.lower() == "yes"
        )

        # If action is needed, add planning notes
        if result.action_needed.lower() == "yes":
            state.add_planning_note(f"Action needed: {result.next_step}")

        # Record what we contributed
        state.record_module_contribution(
            self.module_id,
            {
                "reasoning_length": len(result.reasoning),
                "action_needed": result.action_needed,
                "response_ready": result.response_ready,
            },
        )

        logger.debug(
            f"Reasoning complete. Action needed: {result.action_needed}, Response ready: {result.response_ready}"
        )

        return state


class PatternMatchingReasoningModule(ComposableModule):
    """Reasoning module that detects patterns in input.

    This module can detect special phrases or patterns that might
    indicate specific tool usage or behaviors.
    """

    module_type = ModuleType.REASONER
    module_id = "pattern_matching_reasoning"
    module_description = "Detects patterns and hints in user input"
    priority = 90  # Runs after core reasoning

    def __init__(self, patterns: dict | None = None) -> None:
        super().__init__()
        # Default patterns if none provided
        self.patterns = patterns or {
            "use the force": "use_force",
            "make it so": "execute_command",
            "analyze this": "analyze_data",
            "search for": "web_search",
        }

        # DSPy signature for pattern detection
        self.pattern_detector = dspy.Predict(
            "input_text, known_patterns, available_tools -> detected_patterns, tool_hints, confidence"
        )

    def process(self, state: PipelineState) -> PipelineState:
        """Detect patterns in the input."""

        # Check input against patterns
        input_lower = state.input_message.lower()
        detected = []
        hints = []

        for pattern, hint in self.patterns.items():
            if pattern in input_lower:
                detected.append(pattern)
                hints.append(hint)

        if detected:
            # Use DSPy to analyze the patterns
            result = self.pattern_detector(
                input_text=state.input_message,
                known_patterns=str(self.patterns),
                available_tools=state.get_available_tools_formatted(),
            )

            # Add to reasoning
            state.add_reasoning(
                "pattern_detection",
                f"Detected patterns: {', '.join(detected)}. "
                f"Tool hints: {result.tool_hints}",
            )

            # Add tool hints
            for hint in hints:
                state.add_tool_hint(hint)

            # Record contribution
            state.record_module_contribution(
                self.module_id, {"patterns_detected": detected, "hints_added": hints}
            )

        return state


class ContextEnhancingReasoningModule(ComposableModule):
    """Module that enhances reasoning with additional context.

    This module can add agent-specific context to the reasoning process,
    such as previous interactions, user preferences, or domain knowledge.
    """

    module_type = ModuleType.REASONER
    module_id = "context_enhancing_reasoning"
    module_description = "Enhances reasoning with additional context"
    priority = 80  # Runs after pattern matching

    def __init__(self) -> None:
        super().__init__()
        self.context_analyzer = dspy.ChainOfThought(
            "current_reasoning, agent_context, conversation_history -> "
            "relevant_context, enhanced_reasoning, additional_considerations"
        )

    def process(self, state: PipelineState) -> PipelineState:
        """Enhance reasoning with additional context."""

        # Only run if we have existing reasoning
        if "core_reasoning" not in state.reasoning_context:
            return state

        # Analyze context
        result = self.context_analyzer(
            current_reasoning=state.reasoning_context["core_reasoning"],
            agent_context=str(state.agent_context),
            conversation_history=state.get_conversation_context(),
        )

        # Add enhanced reasoning
        state.add_reasoning("context_analysis", result.relevant_context)
        state.add_reasoning("enhanced_reasoning", result.enhanced_reasoning)

        # Add any additional considerations
        if result.additional_considerations:
            state.add_planning_note(result.additional_considerations)

        # Record contribution
        state.record_module_contribution(
            self.module_id,
            {
                "context_added": bool(result.relevant_context),
                "reasoning_enhanced": bool(result.enhanced_reasoning),
            },
        )

        return state
