"""Agent optimizer for DSPy integration."""

import logging
from typing import Any

import dspy

from ..core.config import OptimizationConfig
from ..core.metrics import MindSwarmMetric

logger = logging.getLogger(__name__)


class AgentOptimizer:
    """Optimizer for Mind-Swarm agents using DSPy."""

    def __init__(
        self,
        config: OptimizationConfig | None = None,
        metric: MindSwarmMetric | None = None,
    ):
        """Initialize the agent optimizer.

        Args:
            config: Optimization configuration
            metric: Metric to use for optimization
        """
        self.config = config or OptimizationConfig()
        self.metric = metric or MindSwarmMetric(weights=self.config.metric_weights)
        self._optimizer = None

    def create_training_examples(
        self, agent_type: str, task_examples: list[dict[str, Any]]
    ) -> list[dspy.Example]:
        """Create training examples for agent optimization.

        Args:
            agent_type: Type of agent being optimized
            task_examples: Raw task examples

        Returns:
            List of DSPy examples
        """
        examples = []

        for task in task_examples:
            # Create DSPy example with inputs and expected outputs
            example = dspy.Example(
                agent_type=agent_type,
                task_description=task.get("task_description", ""),
                context=task.get("context", ""),
                available_tools=task.get("available_tools", ""),
                constraints=task.get("constraints", ""),
                # Expected outputs
                reasoning=task.get("expected_reasoning", ""),
                actions=task.get("expected_actions", ""),
                communications=task.get("expected_communications", ""),
                next_steps=task.get("expected_next_steps", ""),
            ).with_inputs(
                "agent_type",
                "task_description",
                "context",
                "available_tools",
                "constraints",
            )

            # Add metadata for metric evaluation
            if "expected_outputs" in task:
                example.expected_outputs = task["expected_outputs"]
            if "output_format" in task:
                example.output_format = task["output_format"]

            examples.append(example)

        return examples

    def optimize_agent(
        self,
        agent_module: Any,
        training_examples: list[dspy.Example],
        validation_examples: list[dspy.Example] | None = None,
    ) -> Any:
        """Optimize an agent module using training examples.

        Args:
            agent_module: The DSPy agent module to optimize
            training_examples: Training examples
            validation_examples: Optional validation examples

        Returns:
            Optimized agent module
        """
        # Create optimizer based on configuration
        optimizer = self._create_optimizer()

        # Split validation set if not provided
        if validation_examples is None and self.config.validation_split > 0:
            split_idx = int(len(training_examples) * (1 - self.config.validation_split))
            validation_examples = training_examples[split_idx:]
            training_examples = training_examples[:split_idx]

        logger.info(
            f"Starting optimization with {len(training_examples)} training examples "
            f"and {len(validation_examples) if validation_examples else 0} validation examples"
        )

        # Compile the module
        optimized_module = optimizer.compile(
            agent_module,
            trainset=training_examples,
            valset=validation_examples,
            metric=self.metric,
        )

        logger.info("Optimization completed successfully")

        return optimized_module

    def _create_optimizer(self) -> Any:
        """Create the DSPy optimizer based on configuration."""
        optimizer_type = self.config.optimizer_type
        params = self.config.optimizer_params.copy()

        if optimizer_type == "MIPROv2":
            from dspy.teleprompt import MIPROv2

            params.setdefault("num_candidates", 5)
            params.setdefault("init_temperature", 0.7)
            return MIPROv2(metric=self.metric, **params)

        elif optimizer_type == "BootstrapFewShot":
            from dspy.teleprompt import BootstrapFewShot

            params.setdefault("max_bootstrapped_demos", 8)
            params.setdefault("max_labeled_demos", 8)
            return BootstrapFewShot(metric=self.metric, **params)

        elif optimizer_type == "COPRO":
            from dspy.teleprompt import COPRO

            params.setdefault("depth", 3)
            params.setdefault("breadth", 5)
            return COPRO(metric=self.metric, **params)

        else:
            raise ValueError(f"Unknown optimizer type: {optimizer_type}")

    def evaluate_optimization(
        self,
        original_module: Any,
        optimized_module: Any,
        test_examples: list[dspy.Example],
    ) -> dict[str, Any]:
        """Evaluate the improvement from optimization.

        Args:
            original_module: Original unoptimized module
            optimized_module: Optimized module
            test_examples: Test examples for evaluation

        Returns:
            Dictionary with evaluation results
        """
        results: dict[str, Any] = {
            "original_scores": [],
            "optimized_scores": [],
            "detailed_metrics": [],
        }

        for example in test_examples:
            # Evaluate original module
            try:
                original_pred = original_module(**example.inputs())
                original_score = self.metric(example, original_pred)
                results["original_scores"].append(original_score)
            except Exception as e:
                logger.error(f"Error evaluating original module: {e}")
                results["original_scores"].append(0.0)

            # Evaluate optimized module
            try:
                optimized_pred = optimized_module(**example.inputs())
                optimized_score = self.metric(example, optimized_pred)
                results["optimized_scores"].append(optimized_score)

                # Get detailed metrics
                detailed = self.metric.detailed_evaluation(example, optimized_pred)
                results["detailed_metrics"].append(detailed)
            except Exception as e:
                logger.error(f"Error evaluating optimized module: {e}")
                results["optimized_scores"].append(0.0)

        # Calculate summary statistics
        import numpy as np

        original_mean = np.mean(results["original_scores"])
        optimized_mean = np.mean(results["optimized_scores"])
        improvement = (
            (optimized_mean - original_mean) / original_mean * 100
            if original_mean > 0
            else 0
        )

        results["summary"] = {
            "original_mean_score": original_mean,
            "optimized_mean_score": optimized_mean,
            "improvement_percentage": improvement,
            "num_examples": len(test_examples),
        }

        return results
