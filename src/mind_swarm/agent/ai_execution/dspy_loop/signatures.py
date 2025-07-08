"""DSPy signatures for AI loop operations."""

import dspy


class AgentReasoningSignature(dspy.Signature):
    """Signature for agent reasoning about messages and actions."""

    # Inputs
    agent_role = dspy.InputField(desc="The agent's role and responsibilities")
    conversation_history = dspy.InputField(
        desc="Recent conversation messages including tool results"
    )
    available_tools = dspy.InputField(
        desc="List of available tools and their descriptions"
    )
    current_context = dspy.InputField(
        desc="Current task context and any relevant information"
    )

    # Outputs
    reasoning = dspy.OutputField(desc="Step-by-step reasoning about what to do")
    action_needed = dspy.OutputField(desc="Whether tool use is needed (yes/no)")
    response_ready = dspy.OutputField(
        desc="Whether a response can be formulated (yes/no)"
    )


class ToolSelectionSignature(dspy.Signature):
    """Signature for selecting and using tools."""

    # Inputs
    reasoning = dspy.InputField(desc="The reasoning about what needs to be done")
    available_tools = dspy.InputField(
        desc="List of available tools with their descriptions and parameters"
    )
    conversation_context = dspy.InputField(desc="Recent conversation for context")

    # Outputs
    selected_tools = dspy.OutputField(
        desc='JSON array of tool calls, e.g. [{"name": "list_projects", "arguments": {}}] or [{"name": "send_mail", "arguments": {"to": "...", "subject": "...", "body": "..."}}]'
    )
    tool_reasoning = dspy.OutputField(
        desc="Explanation of why these tools were selected"
    )


class StateTransitionSignature(dspy.Signature):
    """Signature for determining agent state transitions."""

    # Inputs
    current_task = dspy.InputField(desc="What the agent is currently working on")
    action_taken = dspy.InputField(
        desc="What action was just taken (tool use or response)"
    )
    task_complete = dspy.InputField(desc="Whether the current task is complete")
    pending_work = dspy.InputField(desc="Any pending work or follow-ups needed")

    # Outputs
    next_state = dspy.OutputField(desc="Next agent state: CONTINUE or WAIT_FOR_MAIL")
    state_reasoning = dspy.OutputField(desc="Why this state was chosen")


class ResponseGenerationSignature(dspy.Signature):
    """Signature for generating agent responses."""

    # Inputs
    agent_role = dspy.InputField(desc="The agent's role and communication style")
    conversation_history = dspy.InputField(desc="Recent conversation messages")
    reasoning = dspy.InputField(desc="The agent's reasoning about the situation")
    tool_results = dspy.InputField(desc="Results from any tools that were used")

    # Outputs
    response = dspy.OutputField(desc="The agent's response message")
    requires_followup = dspy.OutputField(
        desc="Whether follow-up actions are needed (yes/no)"
    )
