"""OpenRouter adapter for DSPy integration."""

import logging
import os
from typing import Any

import dspy

from ..core.config import DSPyConfig

logger = logging.getLogger(__name__)


class OpenRouterAdapter:
    """Adapter for using OpenRouter with DSPy in Mind-Swarm."""

    def __init__(self, config: DSPyConfig | None = None):
        """Initialize the OpenRouter adapter.

        Args:
            config: DSPy configuration (uses defaults if not provided)
        """
        self.config = config or DSPyConfig()
        self._lm = None
        self._configured = False

    def configure(self, **kwargs: Any) -> None:
        """Configure DSPy to use OpenRouter.

        Args:
            **kwargs: Override configuration parameters
        """
        import traceback

        logger.info("OpenRouterAdapter.configure called from:")
        logger.info("".join(traceback.format_stack()))

        # Get API key from config or environment
        api_key = (
            kwargs.get("api_key")
            or self.config.api_key
            or os.getenv("OPENROUTER_API_KEY")
        )
        if not api_key:
            raise ValueError("OpenRouter API key not found in config or environment")

        # Create LM client for OpenRouter
        model_name = kwargs.get("model", self.config.model_name)
        # OpenRouter models already have provider prefixes (e.g., google/, anthropic/, openai/)
        # Don't add any prefix - use the model name as-is
        logger.info(
            f"OpenRouterAdapter using model: {model_name} (from kwargs: {kwargs.get('model')}, config default: {self.config.model_name})"
        )

        self._lm = dspy.LM(
            model=model_name,
            api_base=kwargs.get("api_base", self.config.api_base),
            api_key=api_key,
            max_tokens=kwargs.get("max_tokens", 32000),
            temperature=kwargs.get("temperature", 0.7),
        )

        # Configure DSPy settings - just pass the LM
        dspy.configure(lm=self._lm)

        self._configured = True
        logger.info(f"Configured DSPy with OpenRouter model: {model_name}")

    def get_language_model(self) -> Any:
        """Get the configured language model instance.

        Returns:
            The DSPy language model instance
        """
        if not self._configured:
            self.configure()
        return self._lm

    def test_connection(self) -> bool:
        """Test the connection to OpenRouter.

        Returns:
            True if connection is successful
        """
        try:
            if not self._configured:
                self.configure()

            # Simple test query
            response = self._lm("Hello, please respond with 'OK'")  # type: ignore
            return "OK" in str(response) or "ok" in str(response).lower()
        except Exception as e:
            logger.error(f"OpenRouter connection test failed: {e}")
            return False

    def get_model_info(self) -> dict[str, Any]:
        """Get information about the configured model.

        Returns:
            Dictionary with model information
        """
        return {
            "provider": "openrouter",
            "model": self.config.model_name,
            "api_base": self.config.api_base,
            "max_context_length": self.config.max_context_length,
            "configured": self._configured,
        }

    @staticmethod
    def get_available_models() -> list[str]:
        """Get list of recommended models for Mind-Swarm on OpenRouter.

        Returns:
            List of model names
        """
        return [
            "google/gemini-2.0-flash-001",
            "google/gemini-2.0-exp-1219",
            "anthropic/claude-3.5-sonnet",
            "anthropic/claude-3.5-haiku",
            "openai/gpt-4-turbo",
            "openai/gpt-4o",
            "meta-llama/llama-3.2-90b-instruct",
            "meta-llama/llama-3.3-70b-instruct",
        ]

    def create_optimizer(self, optimizer_type: str = "MIPROv2", **kwargs: Any) -> Any:
        """Create a DSPy optimizer configured for OpenRouter.

        Args:
            optimizer_type: Type of optimizer to create
            **kwargs: Additional optimizer parameters

        Returns:
            Configured DSPy optimizer
        """
        if not self._configured:
            self.configure()

        # Import optimizers
        from dspy.teleprompt import (
            COPRO,
            BootstrapFewShot,
            BootstrapFewShotWithRandomSearch,
            LabeledFewShot,
            MIPROv2,
        )

        optimizer_map = {
            "BootstrapFewShot": BootstrapFewShot,
            "BootstrapFewShotWithRandomSearch": BootstrapFewShotWithRandomSearch,
            "MIPROv2": MIPROv2,
            "COPRO": COPRO,
            "LabeledFewShot": LabeledFewShot,
        }

        if optimizer_type not in optimizer_map:
            raise ValueError(f"Unknown optimizer type: {optimizer_type}")

        optimizer_class = optimizer_map[optimizer_type]

        # Set default parameters based on optimizer type
        if optimizer_type == "MIPROv2":
            kwargs.setdefault("num_trials", self.config.max_optimization_trials)
            kwargs.setdefault("num_candidates", 5)
            kwargs.setdefault("minibatch_size", 4)
            kwargs.setdefault("minibatch_full_eval_steps", 10)

        elif optimizer_type in ["BootstrapFewShot", "BootstrapFewShotWithRandomSearch"]:
            kwargs.setdefault("max_bootstrapped_demos", 8)
            kwargs.setdefault("max_labeled_demos", 8)

        return optimizer_class(**kwargs)

    def estimate_optimization_cost(
        self,
        num_examples: int,
        num_trials: int,
        avg_input_tokens: int = 500,
        avg_output_tokens: int = 200,
    ) -> dict[str, float]:
        """Estimate the cost of running an optimization.

        Args:
            num_examples: Number of training examples
            num_trials: Number of optimization trials
            avg_input_tokens: Average input tokens per example
            avg_output_tokens: Average output tokens per example

        Returns:
            Dictionary with cost estimates
        """
        # Rough estimates based on typical DSPy optimization patterns
        # Each trial typically evaluates on a subset of examples
        eval_fraction = 0.3  # Typical minibatch evaluation

        # Estimate total API calls
        # Initial bootstrapping + trials with evaluations
        bootstrap_calls = num_examples
        trial_calls = num_trials * int(num_examples * eval_fraction)
        total_calls = bootstrap_calls + trial_calls

        # Estimate tokens
        total_input_tokens = total_calls * avg_input_tokens
        total_output_tokens = total_calls * avg_output_tokens

        # Cost estimates (using approximate OpenRouter pricing)
        # Note: Actual costs vary by model
        cost_per_1k_input = 0.001  # $0.001 per 1K input tokens
        cost_per_1k_output = 0.003  # $0.003 per 1K output tokens

        input_cost = (total_input_tokens / 1000) * cost_per_1k_input
        output_cost = (total_output_tokens / 1000) * cost_per_1k_output
        total_cost = input_cost + output_cost

        return {
            "estimated_api_calls": total_calls,
            "estimated_input_tokens": total_input_tokens,
            "estimated_output_tokens": total_output_tokens,
            "estimated_input_cost_usd": round(input_cost, 2),
            "estimated_output_cost_usd": round(output_cost, 2),
            "estimated_total_cost_usd": round(total_cost, 2),
            "note": f"Estimates based on {self.config.model_name} via OpenRouter",  # type: ignore[dict-item]
        }
