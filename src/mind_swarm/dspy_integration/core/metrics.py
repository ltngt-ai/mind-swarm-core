"""Metrics for evaluating DSPy optimizations in Mind-Swarm."""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

import dspy
from pydantic import BaseModel, Field


class MetricResult(BaseModel):
    """Result from a metric evaluation."""

    score: float = Field(description="Overall score (0-1)")
    sub_scores: dict[str, float] = Field(
        default_factory=dict, description="Individual component scores"
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Additional metadata about the evaluation"
    )
    timestamp: datetime = Field(
        default_factory=datetime.utcnow, description="When the metric was evaluated"
    )


class BaseMetric(ABC):
    """Base class for Mind-Swarm DSPy metrics."""

    def __init__(self, name: str, weight: float = 1.0):
        """Initialize the metric.

        Args:
            name: Name of the metric
            weight: Weight of this metric in composite scores
        """
        self.name = name
        self.weight = weight

    @abstractmethod
    def evaluate(
        self, example: dspy.Example, prediction: Any, trace: Any | None = None
    ) -> MetricResult:
        """Evaluate a prediction against an example.

        Args:
            example: The input example with expected output
            prediction: The model's prediction
            trace: Optional execution trace

        Returns:
            MetricResult with scores and metadata
        """
        pass

    def __call__(
        self, example: dspy.Example, prediction: Any, trace: Any | None = None
    ) -> float:
        """Callable interface for DSPy compatibility.

        Returns just the overall score for use with DSPy optimizers.
        """
        result = self.evaluate(example, prediction, trace)
        return result.score


class TaskCompletionMetric(BaseMetric):
    """Metric for evaluating task completion quality."""

    def __init__(self) -> None:
        super().__init__(name="task_completion", weight=0.4)

    def evaluate(
        self, example: dspy.Example, prediction: Any, trace: Any | None = None
    ) -> MetricResult:
        """Evaluate task completion quality."""
        sub_scores = {}

        # Check if required outputs are present
        if hasattr(example, "expected_outputs"):
            expected = set(example.expected_outputs)
            actual = set(prediction.keys()) if isinstance(prediction, dict) else set()
            completeness = len(expected & actual) / len(expected) if expected else 1.0
            sub_scores["completeness"] = completeness
        else:
            sub_scores["completeness"] = 1.0

        # Check output format correctness
        if hasattr(example, "output_format"):
            format_correct = self._check_format(prediction, example.output_format)
            sub_scores["format_correctness"] = float(format_correct)
        else:
            sub_scores["format_correctness"] = 1.0

        # Check semantic correctness (simplified for now)
        if hasattr(example, "expected_content"):
            content_score = self._evaluate_content(prediction, example.expected_content)
            sub_scores["content_quality"] = content_score
        else:
            sub_scores["content_quality"] = 0.8  # Default reasonable score

        # Calculate overall score
        overall_score = sum(sub_scores.values()) / len(sub_scores)

        return MetricResult(
            score=overall_score,
            sub_scores=sub_scores,
            metadata={
                "prediction_type": type(prediction).__name__,
                "has_trace": trace is not None,
            },
        )

    def _check_format(self, prediction: Any, expected_format: str) -> bool:
        """Check if prediction matches expected format."""
        if expected_format == "dict" and isinstance(prediction, dict):
            return True
        elif expected_format == "str" and isinstance(prediction, str):
            return True
        elif expected_format == "list" and isinstance(prediction, list):
            return True
        return False

    def _evaluate_content(self, prediction: Any, expected_content: Any) -> float:
        """Evaluate content quality (simplified implementation)."""
        # This is a placeholder - in production, use more sophisticated
        # content evaluation (e.g., semantic similarity, LLM-as-judge)
        if isinstance(prediction, str) and isinstance(expected_content, str):
            # Simple word overlap metric
            pred_words = set(prediction.lower().split())
            exp_words = set(expected_content.lower().split())
            if not exp_words:
                return 1.0
            overlap = len(pred_words & exp_words) / len(exp_words)
            return min(overlap * 1.5, 1.0)  # Boost partial matches
        return 0.5  # Default neutral score


class ContextRelevanceMetric(BaseMetric):
    """Metric for evaluating context usage and relevance."""

    def __init__(self) -> None:
        super().__init__(name="context_relevance", weight=0.3)

    def evaluate(
        self, example: dspy.Example, prediction: Any, trace: Any | None = None
    ) -> MetricResult:
        """Evaluate how well the model uses provided context."""
        sub_scores = {}

        # Check if context was utilized
        if hasattr(example, "context"):
            context_items = (
                example.context
                if isinstance(example.context, list)
                else [example.context]
            )
            utilization_score = self._evaluate_context_utilization(
                prediction, context_items
            )
            sub_scores["context_utilization"] = utilization_score
        else:
            sub_scores["context_utilization"] = 1.0

        # Check relevance of response to context
        if hasattr(example, "relevant_topics"):
            relevance_score = self._evaluate_relevance(
                prediction, example.relevant_topics
            )
            sub_scores["topic_relevance"] = relevance_score
        else:
            sub_scores["topic_relevance"] = 1.0

        # Calculate overall score
        overall_score = sum(sub_scores.values()) / len(sub_scores)

        return MetricResult(
            score=overall_score,
            sub_scores=sub_scores,
            metadata={
                "context_provided": hasattr(example, "context"),
                "topics_checked": hasattr(example, "relevant_topics"),
            },
        )

    def _evaluate_context_utilization(
        self, prediction: Any, context_items: list[Any]
    ) -> float:
        """Evaluate how well context was utilized."""
        # Simplified implementation - check for key terms from context
        if isinstance(prediction, str):
            pred_lower = prediction.lower()
            utilized = 0.0
            for item in context_items:
                if isinstance(item, str):
                    # Check for key terms (words > 4 chars)
                    key_terms = [w for w in item.split() if len(w) > 4]
                    if key_terms:
                        matches = sum(
                            1 for term in key_terms if term.lower() in pred_lower
                        )
                        utilized += matches / len(key_terms)
            return min(utilized / len(context_items), 1.0) if context_items else 1.0
        return 0.5

    def _evaluate_relevance(self, prediction: Any, topics: list[str]) -> float:
        """Evaluate relevance to expected topics."""
        if isinstance(prediction, str) and topics:
            pred_lower = prediction.lower()
            matches = sum(1 for topic in topics if topic.lower() in pred_lower)
            return matches / len(topics)
        return 0.5


class CoordinationEfficiencyMetric(BaseMetric):
    """Metric for evaluating multi-agent coordination efficiency."""

    def __init__(self) -> None:
        super().__init__(name="coordination_efficiency", weight=0.3)

    def evaluate(
        self, example: dspy.Example, prediction: Any, trace: Any | None = None
    ) -> MetricResult:
        """Evaluate coordination efficiency in multi-agent scenarios."""
        sub_scores = {}

        # Check handoff efficiency
        if hasattr(example, "expected_handoffs"):
            handoff_score = self._evaluate_handoffs(
                prediction, example.expected_handoffs
            )
            sub_scores["handoff_efficiency"] = handoff_score
        else:
            sub_scores["handoff_efficiency"] = 1.0

        # Check communication clarity
        if (
            hasattr(prediction, "communications")
            or isinstance(prediction, dict)
            and "communications" in prediction
        ):
            clarity_score = self._evaluate_communication_clarity(prediction)
            sub_scores["communication_clarity"] = clarity_score
        else:
            sub_scores["communication_clarity"] = 1.0

        # Check task distribution
        if hasattr(example, "agent_capabilities"):
            distribution_score = self._evaluate_task_distribution(
                prediction, example.agent_capabilities
            )
            sub_scores["task_distribution"] = distribution_score
        else:
            sub_scores["task_distribution"] = 1.0

        # Calculate overall score
        overall_score = sum(sub_scores.values()) / len(sub_scores)

        return MetricResult(
            score=overall_score,
            sub_scores=sub_scores,
            metadata={
                "coordination_evaluated": True,
                "num_agents": getattr(example, "num_agents", 1),
            },
        )

    def _evaluate_handoffs(
        self, prediction: Any, expected_handoffs: list[str]
    ) -> float:
        """Evaluate agent handoff efficiency."""
        # Simplified - check if handoffs are mentioned
        if isinstance(prediction, str):
            mentioned = sum(
                1
                for handoff in expected_handoffs
                if handoff.lower() in prediction.lower()
            )
            return mentioned / len(expected_handoffs) if expected_handoffs else 1.0
        return 0.5

    def _evaluate_communication_clarity(self, prediction: Any) -> float:
        """Evaluate clarity of agent communications."""
        # Simplified - check for clear structure
        comms = (
            prediction.get("communications", []) if isinstance(prediction, dict) else []
        )
        if not comms:
            return 1.0  # No communications needed

        clear_comms = 0
        for comm in comms:
            if isinstance(comm, dict):
                # Check for required fields
                if all(field in comm for field in ["to", "subject", "body"]):
                    clear_comms += 1

        return clear_comms / len(comms) if comms else 1.0

    def _evaluate_task_distribution(
        self, prediction: Any, agent_capabilities: dict[str, list[str]]
    ) -> float:
        """Evaluate how well tasks are distributed based on agent capabilities."""
        # Simplified - check if appropriate agents are assigned
        if isinstance(prediction, dict) and "task_assignments" in prediction:
            assignments = prediction["task_assignments"]
            appropriate = 0
            total = 0

            for task, agent in assignments.items():
                total += 1
                if agent in agent_capabilities:
                    # Check if agent has relevant capability
                    capabilities = agent_capabilities[agent]
                    if any(cap.lower() in task.lower() for cap in capabilities):
                        appropriate += 1

            return appropriate / total if total > 0 else 1.0
        return 0.5


class MindSwarmMetric:
    """Composite metric for Mind-Swarm DSPy optimization."""

    def __init__(
        self,
        weights: dict[str, float] | None = None,
        metrics: list[BaseMetric] | None = None,
    ):
        """Initialize the composite metric.

        Args:
            weights: Optional weight overrides for metrics
            metrics: Optional list of metrics to use
        """
        self.metrics = metrics or [
            TaskCompletionMetric(),
            ContextRelevanceMetric(),
            CoordinationEfficiencyMetric(),
        ]

        # Apply weight overrides if provided
        if weights:
            for metric in self.metrics:
                if metric.name in weights:
                    metric.weight = weights[metric.name]

        # Normalize weights
        total_weight = sum(m.weight for m in self.metrics)
        for metric in self.metrics:
            metric.weight /= total_weight

    def __call__(
        self, example: dspy.Example, prediction: Any, trace: Any | None = None
    ) -> float:
        """Evaluate prediction using all metrics.

        Returns weighted average score for DSPy optimization.
        """
        total_score = 0.0

        for metric in self.metrics:
            score = metric(example, prediction, trace)
            total_score += score * metric.weight

        return total_score

    def detailed_evaluation(
        self, example: dspy.Example, prediction: Any, trace: Any | None = None
    ) -> dict[str, MetricResult]:
        """Get detailed evaluation results from all metrics.

        Returns:
            Dictionary mapping metric names to their detailed results
        """
        results = {}

        for metric in self.metrics:
            results[metric.name] = metric.evaluate(example, prediction, trace)

        return results
