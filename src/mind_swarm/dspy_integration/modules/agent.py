"""DSPy module for optimized Mind-Swarm agents."""

from typing import Any

import dspy

from ..core.base import DSPyModule, DSPySignature


class AgentSignature(DSPySignature):
    """Signature for Mind-Swarm agent interactions."""

    def __init__(self) -> None:
        super().__init__(
            input_fields={
                "agent_type": "Type of the agent (e.g., project_foreman, code_engineer)",
                "task_description": "Description of the task to perform",
                "context": "Relevant context including project info and previous messages",
                "available_tools": "List of tools available to the agent",
                "constraints": "Any constraints or requirements for the task",
            },
            output_fields={
                "reasoning": "Agent's reasoning about the task",
                "actions": "List of actions to take",
                "communications": "Messages to send to other agents",
                "next_steps": "Recommended next steps",
            },
        )


class OptimizedAgent(DSPyModule):
    """DSPy-optimized agent module for Mind-Swarm."""

    def __init__(self, agent_type: str, signature: DSPySignature | None = None):
        """Initialize the optimized agent.

        Args:
            agent_type: Type of agent (e.g., project_foreman)
            signature: Optional custom signature
        """
        self.agent_type = agent_type
        super().__init__(signature or AgentSignature())

    def build_module(self) -> dspy.Module:
        """Build the DSPy module for the agent."""

        class AgentModule(dspy.Module):
            """Inner DSPy module for agent optimization."""

            def __init__(self, signature_str: str, agent_type: str):
                super().__init__()
                self.agent_type = agent_type

                # Create chain-of-thought modules for different aspects
                self.task_analyzer = dspy.ChainOfThought(
                    "task_description, context -> task_analysis, requirements"
                )

                self.action_planner = dspy.ChainOfThought(
                    "task_analysis, available_tools, constraints -> action_plan"
                )

                self.communication_generator = dspy.ChainOfThought(
                    "task_analysis, action_plan, context -> communications"
                )

                self.synthesizer = dspy.Predict(signature_str)

            def forward(
                self,
                agent_type: str,
                task_description: str,
                context: str,
                available_tools: str,
                constraints: str = "",
            ) -> dspy.Prediction:
                """Execute the agent logic."""

                # Analyze the task (to be used in future enhancements)
                # task_analysis = self.task_analyzer(
                #     task_description=task_description, context=context
                # )

                # Plan actions (to be used in future enhancements)
                # action_plan = self.action_planner(
                #     task_analysis=task_analysis.task_analysis,
                #     available_tools=available_tools,
                #     constraints=constraints,
                # )

                # Generate communications (to be used in future enhancements)
                # communications = self.communication_generator(
                #     task_analysis=task_analysis.task_analysis,
                #     action_plan=action_plan.action_plan,
                #     context=context,
                # )

                # Synthesize final output
                return self.synthesizer(
                    agent_type=agent_type,
                    task_description=task_description,
                    context=context,
                    available_tools=available_tools,
                    constraints=constraints,
                )

        if self.signature is None:
            raise ValueError("Signature is required for building module")
        return AgentModule(
            signature_str=self.signature.to_dspy_signature(), agent_type=self.agent_type
        )

    def optimize_for_task_type(self, task_type: str) -> None:
        """Optimize the agent for a specific task type.

        Args:
            task_type: Type of task to optimize for
        """
        # This would be implemented to adjust the module structure
        # based on the task type
        pass

    def get_optimized_prompt(
        self, task_description: str, context: dict[str, Any], **kwargs: Any
    ) -> str:
        """Get an optimized prompt for the given task.

        Args:
            task_description: Description of the task
            context: Task context
            **kwargs: Additional parameters

        Returns:
            Optimized prompt string
        """
        # Convert context to string representation
        context_str = self._format_context(context)
        available_tools = kwargs.get("available_tools", [])
        tools_str = ", ".join(available_tools) if available_tools else "standard tools"

        # Execute the module
        result = self.forward(
            agent_type=self.agent_type,
            task_description=task_description,
            context=context_str,
            available_tools=tools_str,
            constraints=kwargs.get("constraints", ""),
        )

        # Format the result as a prompt
        return self._format_as_prompt(result)

    def _format_context(self, context: dict[str, Any]) -> str:
        """Format context dictionary as a string."""
        parts = []

        if "project" in context:
            parts.append(f"Project: {context['project']}")

        if "recent_messages" in context:
            parts.append(f"Recent Messages: {len(context['recent_messages'])} messages")

        if "task_state" in context:
            parts.append(f"Task State: {context['task_state']}")

        return "\n".join(parts)

    def _format_as_prompt(self, result: Any) -> str:
        """Format the DSPy result as a prompt."""
        prompt_parts = [
            f"You are a {self.agent_type} agent in the Mind-Swarm system.",
            "",
            "Based on your analysis:",
        ]

        if hasattr(result, "reasoning"):
            prompt_parts.append(f"Reasoning: {result.reasoning}")

        if hasattr(result, "actions"):
            prompt_parts.append(f"Planned Actions: {result.actions}")

        if hasattr(result, "communications"):
            prompt_parts.append(f"Communications: {result.communications}")

        if hasattr(result, "next_steps"):
            prompt_parts.append(f"Next Steps: {result.next_steps}")

        return "\n".join(prompt_parts)
