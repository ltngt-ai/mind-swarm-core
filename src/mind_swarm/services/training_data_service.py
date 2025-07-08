"""
Training data collection service for agent optimization.

This service collects decision-making data from agents (particularly Project Foreman)
to enable future optimization and improvement of agent behaviors.
"""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from mind_swarm.core.logging import get_logger
from mind_swarm.services.project_service import ProjectService
from mind_swarm.services.service_registry import get_service_registry

logger = get_logger(__name__)


class DecisionType(Enum):
    """Types of decisions made by agents."""

    TASK_CREATION = "task_creation"
    TASK_ASSIGNMENT = "task_assignment"
    TASK_MONITORING = "task_monitoring"
    TASK_REASSIGNMENT = "task_reassignment"
    COMMUNICATION = "communication"
    GENERAL_TOOL_USE = "general_tool_use"


@dataclass
class Decision:
    """Represents a decision made by an agent."""

    timestamp: str
    project_id: str
    agent_id: str
    agent_type: str
    decision_type: DecisionType
    input_context: dict[str, Any]
    reasoning: str
    output: dict[str, Any]
    tool_used: str | None = None
    outcome: str | None = None
    feedback: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None


class TrainingDataService:
    """Service for collecting training data from agent decisions."""

    def __init__(self) -> None:
        """Initialize the training data service."""
        self._enabled = True
        self._collectors: dict[str, bool] = {}  # project_id -> enabled
        logger.info("TrainingDataService initialized")

    def is_enabled_for_project(self, project_id: str) -> bool:
        """Check if training data collection is enabled for a project."""
        return self._enabled and self._collectors.get(project_id, True)

    def enable_for_project(self, project_id: str) -> None:
        """Enable training data collection for a project."""
        self._collectors[project_id] = True
        logger.info(f"Training data collection enabled for project: {project_id}")

    def disable_for_project(self, project_id: str) -> None:
        """Disable training data collection for a project."""
        self._collectors[project_id] = False
        logger.info(f"Training data collection disabled for project: {project_id}")

    def _get_training_data_path(self, project_id: str) -> Path:
        """Get the training data directory for a project."""
        # Get project service to find project path
        registry = get_service_registry()
        project_service = registry.get(ProjectService)

        if project_service:
            project = project_service.get_project(project_id)
            if project and project.path:
                from mind_swarm.utils.constants import PROJECT_MARKER_DIR

                training_path = (
                    Path(project.path) / PROJECT_MARKER_DIR / "training_data"
                )
                training_path.mkdir(parents=True, exist_ok=True)
                return training_path

        # Fallback to a default location
        from mind_swarm.utils.constants import DEFAULT_DATA_DIR_NAME

        fallback_path = (
            Path.home() / DEFAULT_DATA_DIR_NAME / "training_data" / project_id
        )
        fallback_path.mkdir(parents=True, exist_ok=True)
        return fallback_path

    async def log_decision(
        self,
        project_id: str,
        agent_id: str,
        agent_type: str,
        decision_type: DecisionType,
        input_context: dict[str, Any],
        reasoning: str,
        output: dict[str, Any],
        tool_used: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str | None:
        """Log a decision made by an agent."""
        if not self.is_enabled_for_project(project_id):
            return None

        decision = Decision(
            timestamp=datetime.utcnow().isoformat() + "Z",
            project_id=project_id,
            agent_id=agent_id,
            agent_type=agent_type,
            decision_type=decision_type,
            input_context=input_context,
            reasoning=reasoning,
            output=output,
            tool_used=tool_used,
            metadata=metadata,
        )

        # Convert to dict and handle enum
        decision_dict = asdict(decision)
        decision_dict["decision_type"] = decision.decision_type.value

        # Write to decisions file
        training_path = self._get_training_data_path(project_id)
        decisions_file = training_path / f"{agent_type}_decisions.jsonl"

        try:
            with open(decisions_file, "a") as f:
                f.write(json.dumps(decision_dict) + "\n")

            logger.debug(
                f"Logged {decision_type.value} decision for {agent_type} "
                f"in project {project_id}"
            )
            return decision.timestamp
        except Exception as e:
            logger.error(f"Failed to log decision: {e}")
            return None

    async def log_tool_execution(
        self,
        project_id: str,
        agent_id: str,
        agent_type: str,
        tool_name: str,
        tool_args: dict[str, Any],
        tool_result: Any,
        reasoning: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> str | None:
        """Log a tool execution for training data."""
        if not self.is_enabled_for_project(project_id):
            return None

        # Determine decision type based on tool
        decision_type = self._get_decision_type_for_tool(tool_name)

        input_context = {
            "tool_name": tool_name,
            "tool_args": tool_args,
            "agent_context": context or {},
        }

        output = {
            "result": tool_result,
            "success": True,  # Can be updated based on actual outcome
        }

        return await self.log_decision(
            project_id=project_id,
            agent_id=agent_id,
            agent_type=agent_type,
            decision_type=decision_type,
            input_context=input_context,
            reasoning=reasoning or "No reasoning provided",
            output=output,
            tool_used=tool_name,
        )

    def _get_decision_type_for_tool(self, tool_name: str) -> DecisionType:
        """Map tool names to decision types."""
        tool_mapping = {
            "create_task": DecisionType.TASK_CREATION,
            "assign_task": DecisionType.TASK_ASSIGNMENT,
            "monitor_task": DecisionType.TASK_MONITORING,
            "reassign_task": DecisionType.TASK_REASSIGNMENT,
            "send_mail": DecisionType.COMMUNICATION,
            "send_message": DecisionType.COMMUNICATION,
        }
        return tool_mapping.get(tool_name, DecisionType.GENERAL_TOOL_USE)

    async def update_decision_outcome(
        self,
        project_id: str,
        agent_type: str,
        decision_timestamp: str,
        outcome: str,
        feedback: dict[str, Any],
    ) -> None:
        """Update a decision with its outcome after completion."""
        if not self.is_enabled_for_project(project_id):
            return

        training_path = self._get_training_data_path(project_id)
        decisions_file = training_path / f"{agent_type}_decisions.jsonl"

        if not decisions_file.exists():
            return

        # Read all decisions
        decisions = []
        with open(decisions_file) as f:
            for line in f:
                decisions.append(json.loads(line))

        # Update the matching decision
        updated = False
        for decision in decisions:
            if decision["timestamp"] == decision_timestamp:
                decision["outcome"] = outcome
                decision["feedback"] = feedback
                updated = True
                break

        if updated:
            # Write back
            with open(decisions_file, "w") as f:
                for decision in decisions:
                    f.write(json.dumps(decision) + "\n")
            logger.debug(
                f"Updated decision outcome for {agent_type} in project {project_id}"
            )

    async def export_training_examples(
        self, project_id: str, agent_type: str, min_quality_score: float = 0.8
    ) -> list[dict[str, Any]]:
        """Export collected data in DSPy training format."""
        training_path = self._get_training_data_path(project_id)
        decisions_file = training_path / f"{agent_type}_decisions.jsonl"

        if not decisions_file.exists():
            return []

        examples = []

        # Read decisions with outcomes
        with open(decisions_file) as f:
            for line in f:
                decision = json.loads(line)
                if decision.get("outcome") and decision.get("feedback"):
                    quality_score = decision["feedback"].get("quality_score", 0)
                    if quality_score >= min_quality_score:
                        # Format for DSPy
                        example = {
                            "context": decision["input_context"],
                            "decision_type": decision.get("decision_type", "unknown"),
                            "reasoning": decision["reasoning"],
                            "action": {
                                "tool": decision["tool_used"],
                                "output": decision["output"],
                            },
                            "outcome": decision["outcome"],
                            "quality_score": quality_score,
                        }
                        examples.append(example)

        logger.info(
            f"Exported {len(examples)} training examples for {agent_type} "
            f"in project {project_id}"
        )
        return examples

    def create_tool_wrapper(
        self,
        tool_func: Callable,
        tool_name: str,
        agent_type: str,
        extract_reasoning: Callable[[dict[str, Any]], str | None] | None = None,
    ) -> Callable:
        """Create a wrapper that logs tool usage for training data.

        Args:
            tool_func: The original tool function
            tool_name: Name of the tool
            agent_type: Type of agent using the tool
            extract_reasoning: Optional function to extract reasoning from context

        Returns:
            Wrapped tool function
        """

        async def wrapped(context: dict[str, Any], **kwargs: Any) -> Any:
            # Handle both dict and object contexts
            if hasattr(context, "project_id"):
                project_id = context.project_id
                agent_id = getattr(context, "agent_id", None)
            else:
                project_id = context.get("project_id")
                agent_id = context.get("agent_id")

            # Skip if no project context or collection disabled
            if not project_id or not self.is_enabled_for_project(project_id):
                return await tool_func(context, **kwargs)

            # Extract reasoning if function provided
            reasoning = None
            if extract_reasoning:
                reasoning = extract_reasoning(context)

            # Execute original tool
            result = await tool_func(context, **kwargs)

            # Log the execution
            await self.log_tool_execution(
                project_id=project_id,
                agent_id=agent_id or "unknown",
                agent_type=agent_type,
                tool_name=tool_name,
                tool_args=kwargs,
                tool_result=result,
                reasoning=reasoning,
                context={
                    k: v
                    for k, v in (
                        context.items()
                        if hasattr(context, "items")
                        else vars(context).items()
                    )
                    if k
                    not in [
                        "ai_loop",
                        "narrative_logger",
                        "session",
                        "_service_registry",
                    ]
                },
            )

            return result

        # Preserve original function attributes
        wrapped.__name__ = tool_func.__name__
        wrapped.__doc__ = tool_func.__doc__
        return wrapped


# Singleton instance
_training_data_service: TrainingDataService | None = None


def get_training_data_service() -> TrainingDataService:
    """Get the singleton training data service instance."""
    global _training_data_service
    if _training_data_service is None:
        _training_data_service = TrainingDataService()
    return _training_data_service
