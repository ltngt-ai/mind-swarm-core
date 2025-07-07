"""DSPy module for project_foreman agent optimization."""

from typing import Any

import dspy

from ..core.base import DSPyModule, DSPySignature


class ProjectForemanSignature(DSPySignature):
    """Signature for project foreman agent tasks."""

    def __init__(self) -> None:
        super().__init__(
            input_fields={
                "project_context": "Current project state and requirements",
                "task_requirements": "Specific requirements for the current task",
                "available_resources": "Available team members and their capabilities",
                "timeline": "Project timeline and deadlines",
                "constraints": "Any constraints or limitations",
            },
            output_fields={
                "task_analysis": "Analysis of the task and its requirements",
                "resource_allocation": "Proposed allocation of resources",
                "action_plan": "Detailed action plan with steps",
                "risk_assessment": "Identified risks and mitigation strategies",
                "success_criteria": "Clear success criteria for the task",
            },
        )


class ProjectForemanModule(DSPyModule):
    """DSPy module for optimizing project foreman agent behavior."""

    def __init__(self) -> None:
        """Initialize the project foreman module."""
        super().__init__(ProjectForemanSignature())

    def build_module(self) -> dspy.Module:
        """Build the DSPy module for project foreman optimization."""

        class ForemanModule(dspy.Module):
            """Inner DSPy module for project foreman."""

            def __init__(self, signature_str: str) -> None:
                super().__init__()

                # Task analysis chain
                self.task_analyzer = dspy.ChainOfThought(
                    """project_context, task_requirements, constraints ->
                    task_complexity, key_challenges, dependencies, priority_level"""
                )

                # Resource planning chain
                self.resource_planner = dspy.ChainOfThought(
                    """task_complexity, available_resources, timeline ->
                    required_skills, team_composition, effort_estimation"""
                )

                # Action planning chain
                self.action_planner = dspy.ChainOfThought(
                    """task_requirements, team_composition, dependencies, timeline ->
                    step_by_step_plan, milestones, deliverables"""
                )

                # Risk assessment chain
                self.risk_assessor = dspy.ChainOfThought(
                    """task_complexity, key_challenges, timeline, constraints ->
                    potential_risks, impact_analysis, mitigation_strategies"""
                )

                # Final synthesis
                self.synthesizer = dspy.Predict(signature_str)

            def forward(
                self,
                project_context: str,
                task_requirements: str,
                available_resources: str,
                timeline: str,
                constraints: str = "",
            ) -> dspy.Prediction:
                """Execute the project foreman logic."""

                # Analyze the task (to be used in future enhancements)
                # task_analysis = self.task_analyzer(
                #     project_context=project_context,
                #     task_requirements=task_requirements,
                #     constraints=constraints,
                # )

                # Plan resource allocation (to be used in future enhancements)
                # resource_plan = self.resource_planner(
                #     task_complexity=task_analysis.task_complexity,
                #     available_resources=available_resources,
                #     timeline=timeline,
                # )

                # Create action plan (to be used in future enhancements)
                # action_plan = self.action_planner(
                #     task_requirements=task_requirements,
                #     team_composition=resource_plan.team_composition,
                #     dependencies=task_analysis.dependencies,
                #     timeline=timeline,
                # )

                # Assess risks (to be used in future enhancements)
                # risk_assessment = self.risk_assessor(
                #     task_complexity=task_analysis.task_complexity,
                #     key_challenges=task_analysis.key_challenges,
                #     timeline=timeline,
                #     constraints=constraints,
                # )

                # Synthesize final output
                return self.synthesizer(
                    project_context=project_context,
                    task_requirements=task_requirements,
                    available_resources=available_resources,
                    timeline=timeline,
                    constraints=constraints,
                )

        if self.signature is None:
            raise ValueError("Signature is required for building module")
        return ForemanModule(self.signature.to_dspy_signature())

    def generate_foreman_prompt(
        self, project_context: dict[str, Any], task: dict[str, Any]
    ) -> str:
        """Generate an optimized prompt for the project foreman.

        Args:
            project_context: Current project context
            task: Task to be performed

        Returns:
            Optimized prompt string
        """
        # Format inputs
        context_str = self._format_project_context(project_context)
        task_str = task.get("description", "")
        resources_str = self._format_resources(project_context.get("team", []))
        timeline_str = task.get("timeline", "No specific timeline")
        constraints_str = task.get("constraints", "")

        # Execute the module
        result = self.forward(
            project_context=context_str,
            task_requirements=task_str,
            available_resources=resources_str,
            timeline=timeline_str,
            constraints=constraints_str,
        )

        # Format as prompt
        return self._format_as_foreman_prompt(result, project_context, task)

    def _format_project_context(self, context: dict[str, Any]) -> str:
        """Format project context for the module."""
        parts = []

        if "project_id" in context:
            parts.append(f"Project ID: {context['project_id']}")

        if "description" in context:
            parts.append(f"Description: {context['description']}")

        if "current_phase" in context:
            parts.append(f"Current Phase: {context['current_phase']}")

        if "recent_activities" in context:
            parts.append(
                f"Recent Activities: {len(context['recent_activities'])} items"
            )

        return "\n".join(parts)

    def _format_resources(self, team: list[dict[str, Any]]) -> str:
        """Format team resources."""
        if not team:
            return "No team members assigned yet"

        resources = []
        for member in team:
            agent_type = member.get("agent_type", "unknown")
            skills = member.get("skills", [])
            resources.append(f"- {agent_type}: {', '.join(skills)}")

        return "\n".join(resources)

    def _format_as_foreman_prompt(
        self, result: Any, project_context: dict[str, Any], task: dict[str, Any]
    ) -> str:
        """Format the DSPy result as a project foreman prompt."""
        prompt_parts = [
            "You are a project foreman agent in the Mind-Swarm system.",
            f"Project: {project_context.get('project_id', 'Unknown')}",
            "",
            "Based on the optimization analysis:",
            "",
        ]

        if hasattr(result, "task_analysis"):
            prompt_parts.extend(["## Task Analysis", result.task_analysis, ""])

        if hasattr(result, "resource_allocation"):
            prompt_parts.extend(
                ["## Resource Allocation", result.resource_allocation, ""]
            )

        if hasattr(result, "action_plan"):
            prompt_parts.extend(["## Action Plan", result.action_plan, ""])

        if hasattr(result, "risk_assessment"):
            prompt_parts.extend(["## Risk Assessment", result.risk_assessment, ""])

        if hasattr(result, "success_criteria"):
            prompt_parts.extend(["## Success Criteria", result.success_criteria, ""])

        prompt_parts.extend(
            [
                "Use this analysis to guide your decision-making and coordination efforts.",
                "Communicate clearly with team members and ensure alignment with project goals.",
            ]
        )

        return "\n".join(prompt_parts)
