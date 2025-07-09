"""Response generation modules for composable DSPy pipeline.

These modules generate responses based on reasoning and tool results.
"""


import dspy

from mind_swarm.core.logging import get_logger

from ..composable_module import ComposableModule
from ..pipeline_state import ModuleType, PipelineState

logger = get_logger(__name__)


class ResponseGenerationSignature(dspy.Signature):
    """Signature for generating agent responses."""

    agent_role = dspy.InputField(desc="The role/purpose of this agent")
    conversation_history = dspy.InputField(desc="Recent conversation history")
    reasoning = dspy.InputField(desc="The reasoning about the situation")
    tool_results = dspy.InputField(desc="Results from any tools that were used")

    response = dspy.OutputField(desc="The response to send to the user")
    response_type = dspy.OutputField(
        desc="Type of response (answer/clarification/action_result)"
    )


class StateTransitionSignature(dspy.Signature):
    """Signature for determining agent state after response."""

    agent_type = dspy.InputField(desc="Type of agent (ui/project_creator/etc)")
    response_generated = dspy.InputField(desc="Whether a response was generated")
    tools_used = dspy.InputField(desc="List of tools that were used")
    task_description = dspy.InputField(desc="Description of the current task")

    next_state = dspy.OutputField(desc="Next agent state (CONTINUE/WAIT_FOR_MAIL)")
    state_reasoning = dspy.OutputField(desc="Why this state was chosen")


class StandardResponseGenerator(ComposableModule):
    """Standard response generation module.

    This module generates responses based on reasoning and tool results,
    and determines the next agent state.
    """

    module_type = ModuleType.GENERATOR
    module_id = "standard_response_generator"
    module_description = "Generates responses and determines agent state"
    priority = 100

    def __init__(self) -> None:
        super().__init__()
        self.response_generator = dspy.ChainOfThought(ResponseGenerationSignature)
        self.state_determiner = dspy.Predict(StateTransitionSignature)

    def should_run(self, state: PipelineState) -> bool:
        """Run if response is ready and no response generated yet."""
        return (
            state.extracted_info.get("response_ready", False)
            and not state.has_response()
        )

    def process(self, state: PipelineState) -> PipelineState:
        """Generate response and determine next state."""

        # Extract tool results from recent messages
        tool_results = self._extract_tool_results(state)

        # Generate response
        response_result = self.response_generator(
            agent_role=state.agent_role,
            conversation_history=state.get_conversation_context(),
            reasoning=state.get_all_reasoning(),
            tool_results=tool_results,
        )

        # Determine state
        tools_used = [tc.tool_name for tc in state.selected_tools]

        # Log what we're passing to state determiner
        logger.debug("StateTransitionSignature inputs:")
        logger.debug(f"  agent_type: {state.agent_type}")
        logger.debug("  response_generated: yes")
        logger.debug(f"  tools_used: {', '.join(tools_used) if tools_used else 'none'}")
        logger.debug(
            f"  task_description: {state.agent_context.get('current_task', 'Process request')}"
        )

        state_result = self.state_determiner(
            agent_type=state.agent_type,
            response_generated="yes",
            tools_used=", ".join(tools_used) if tools_used else "none",
            task_description=state.agent_context.get("current_task", "Process request"),
        )

        # Log what we got back
        logger.debug("StateTransitionSignature outputs:")
        logger.debug(f"  next_state: {state_result.next_state}")
        logger.debug(f"  state_reasoning: {state_result.state_reasoning}")

        # Set response and state
        state.set_response(response_result.response, state_result.next_state)
        state.final_reasoning = state.get_all_reasoning()

        # Add state reasoning
        state.add_reasoning("state_transition", state_result.state_reasoning)

        # Record contribution
        state.record_module_contribution(
            self.module_id,
            {
                "response_length": len(response_result.response),
                "response_type": response_result.response_type,
                "next_state": state_result.next_state,
            },
        )

        return state

    def _extract_tool_results(self, state: PipelineState) -> str:
        """Extract tool results from conversation history."""
        results = []
        for msg in state.conversation_history[-5:]:  # Last 5 messages
            if msg.role == "tool":
                results.append(f"{msg.name}: {msg.content}")
        return "\n".join(results) if results else "No tool results"


class TemplateResponseGenerator(ComposableModule):
    """Response generator using templates.

    This module can use predefined templates for common response patterns.
    """

    module_type = ModuleType.GENERATOR
    module_id = "template_response_generator"
    module_description = "Generates responses using templates"
    priority = 90  # Lower priority than standard

    def __init__(self, templates: dict[str, str] | None = None) -> None:
        super().__init__()
        # Default templates
        self.templates = templates or {
            "tool_execution": "I'll {action} for you now. {details}",
            "clarification": "I need more information about {topic}. Could you please {request}?",
            "completion": "I've completed {task}. {result}",
            "error": "I encountered an issue: {error}. {suggestion}",
        }

        self.template_selector = dspy.Predict(
            "context, available_templates, task -> selected_template, template_values"
        )

    def should_run(self, state: PipelineState) -> bool:
        """Run if we need a response and certain patterns are detected."""
        if state.has_response():
            return False

        # Check if we have patterns that match templates
        has_tools = state.has_selected_tools()
        has_errors = len(state.error_messages) > 0

        return has_tools or has_errors

    def process(self, state: PipelineState) -> PipelineState:
        """Generate response using templates."""

        # Determine which template to use
        context = {
            "has_tools": state.has_selected_tools(),
            "has_errors": len(state.error_messages) > 0,
            "tools_selected": [tc.tool_name for tc in state.selected_tools],
            "reasoning": state.get_all_reasoning(),
        }

        # Select template
        result = self.template_selector(
            context=str(context),
            available_templates=str(list(self.templates.keys())),
            task=state.agent_context.get("current_task", "Process request"),
        )

        # Parse template values
        try:
            import json

            template_values = json.loads(result.template_values)
        except Exception:
            template_values = {}

        # Generate response
        template_key = result.selected_template
        if template_key in self.templates:
            response = self.templates[template_key].format(**template_values)
            state.set_response(response)

            state.record_module_contribution(
                self.module_id,
                {"template_used": template_key, "template_values": template_values},
            )

        return state


class ConversationalResponseGenerator(ComposableModule):
    """Response generator that maintains conversational flow.

    This module ensures responses feel natural and conversational.
    """

    module_type = ModuleType.GENERATOR
    module_id = "conversational_response_generator"
    module_description = "Generates natural, conversational responses"
    priority = 80

    def __init__(self) -> None:
        super().__init__()
        self.conversational_enhancer = dspy.ChainOfThought(
            "raw_response, conversation_history, agent_personality -> "
            "enhanced_response, tone_adjustments, conversation_flow"
        )

    def should_run(self, state: PipelineState) -> bool:
        """Run if a response exists to enhance."""
        return state.has_response()

    def process(self, state: PipelineState) -> PipelineState:
        """Enhance response to be more conversational."""

        # Get agent personality from context
        personality = state.agent_context.get("personality", "helpful and professional")

        # Enhance the response
        result = self.conversational_enhancer(
            raw_response=state.response,
            conversation_history=state.get_conversation_context(),
            agent_personality=personality,
        )

        # Update response
        state.response = result.enhanced_response

        # Add reasoning about tone
        state.add_reasoning(
            "conversational_enhancement", f"Tone adjustments: {result.tone_adjustments}"
        )

        state.record_module_contribution(
            self.module_id,
            {"enhanced": True, "tone_adjustments": result.tone_adjustments},
        )

        return state
