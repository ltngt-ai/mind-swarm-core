"""Base modules and interfaces for composable DSPy modules.

This module defines the base classes and interfaces that agent-specific
DSPy modules should implement or extend.
"""

from abc import abstractmethod
from typing import Any, Optional

import dspy

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class AgentTaskCompletionModule(dspy.Module):
    """Base module for determining task completion based on agent type.
    
    Note: We use dspy.Module as the base class instead of ABC to avoid
    metaclass conflicts. Subclasses should still implement the abstract methods.
    """

    @abstractmethod
    def is_task_complete(
        self,
        agent_type: str,
        current_task: str,
        action_taken: str,
        tool_results: Optional[str] = None,
        context: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Determine if the current task is complete for this agent type.

        Args:
            agent_type: Type of agent (ui, project_creator, etc.)
            current_task: Description of current task
            action_taken: What action was just taken
            tool_results: Results from any tools used
            context: Additional context

        Returns:
            True if task is complete, False otherwise
        """
        raise NotImplementedError("Subclasses must implement is_task_complete")


class AgentStateTransitionModule(dspy.Module):
    """Base module for agent-specific state transitions.
    
    Note: We use dspy.Module as the base class instead of ABC to avoid
    metaclass conflicts. Subclasses should still implement the abstract methods.
    """

    @abstractmethod
    def determine_next_state(
        self,
        agent_type: str,
        current_task: str,
        task_complete: bool,
        messages_sent: list[dict[str, Any]],
        context: Optional[dict[str, Any]] = None,
    ) -> str:
        """Determine next agent state based on agent type and context.

        Args:
            agent_type: Type of agent
            current_task: Current task description
            task_complete: Whether task is complete
            messages_sent: List of messages sent in this session
            context: Additional context

        Returns:
            Next state: "CONTINUE" or "WAIT_FOR_MAIL"
        """
        raise NotImplementedError("Subclasses must implement determine_next_state")


class AgentResponseEnhancerModule(dspy.Module):
    """Base module for enhancing agent responses.
    
    Note: We use dspy.Module as the base class instead of ABC to avoid
    metaclass conflicts. Subclasses should still implement the abstract methods.
    """

    @abstractmethod
    def enhance_response(
        self,
        agent_type: str,
        base_response: str,
        context: Optional[dict[str, Any]] = None,
    ) -> str:
        """Enhance or modify agent response based on type.

        Args:
            agent_type: Type of agent
            base_response: The base response generated
            context: Additional context

        Returns:
            Enhanced response
        """
        raise NotImplementedError("Subclasses must implement enhance_response")


class DefaultTaskCompletionModule(AgentTaskCompletionModule):
    """Default implementation of task completion logic."""

    def __init__(self) -> None:
        super().__init__()
        # Could use a DSPy signature here for more sophisticated logic
        self.completion_check = dspy.Predict(
            "current_task, action_taken, tool_results -> task_complete: bool"
        )

    def is_task_complete(
        self,
        agent_type: str,
        current_task: str,
        action_taken: str,
        tool_results: Optional[str] = None,
        context: Optional[dict[str, Any]] = None,
    ) -> bool:
        """Default task completion logic."""
        # For now, use simple heuristics
        # Later this can use the DSPy predictor

        # If we sent a response, task is usually complete
        if action_taken == "response_generated":
            return True

        # If we used tools and got results, continue processing
        if action_taken == "tools_used" and tool_results:
            return False

        # Default to complete
        return True


class DefaultStateTransitionModule(AgentStateTransitionModule):
    """Default implementation of state transitions."""

    def determine_next_state(
        self,
        agent_type: str,
        current_task: str,
        task_complete: bool,
        messages_sent: list[dict[str, Any]],
        context: Optional[dict[str, Any]] = None,
    ) -> str:
        """Default state transition logic."""
        # If task is not complete, continue
        if not task_complete:
            return "CONTINUE"

        # Default to waiting for mail
        return "WAIT_FOR_MAIL"


class ComposableReActModule(dspy.Module):
    """Enhanced ReAct module that uses composable sub-modules."""

    def __init__(
        self,
        task_completion_module: Optional[AgentTaskCompletionModule] = None,
        state_transition_module: Optional[AgentStateTransitionModule] = None,
        response_enhancer_module: Optional[AgentResponseEnhancerModule] = None,
    ):
        super().__init__()

        # Use provided modules or defaults
        self.task_completion = task_completion_module or DefaultTaskCompletionModule()
        self.state_transition = (
            state_transition_module or DefaultStateTransitionModule()
        )
        self.response_enhancer = response_enhancer_module  # Optional, no default

        # Import base modules from existing implementation
        from .modules import (
            AgentReasoningModule,
            ResponseGenerationModule,
            ToolSelectionModule,
        )

        # Core ReAct components
        self.reasoner = AgentReasoningModule()
        self.tool_selector = ToolSelectionModule()
        self.response_generator = ResponseGenerationModule()

    def forward(
        self,
        agent_role: str,
        agent_type: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        current_context: str = "",
    ) -> dict[str, Any]:
        """Execute ReAct loop with composable modules."""

        # Format conversation and tools
        conversation_history = self._format_conversation(messages)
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

            # Enhance response if enhancer is available
            final_response = response_result.response
            if self.response_enhancer:
                final_response = self.response_enhancer.enhance_response(
                    agent_type=agent_type,
                    base_response=final_response,
                    context={"reasoning": reasoning_result.reasoning},
                )

            # Determine if task is complete using composable module
            task_complete = self.task_completion.is_task_complete(
                agent_type=agent_type,
                current_task=current_context,
                action_taken="response_generated",
                tool_results=self._extract_tool_results(messages),
            )

            # Determine state using composable module
            messages_sent = [msg for msg in messages if msg.get("role") == "assistant"]
            state = self.state_transition.determine_next_state(
                agent_type=agent_type,
                current_task=current_context,
                task_complete=task_complete,
                messages_sent=messages_sent,
            )

            return {
                "type": "response",
                "content": final_response,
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
