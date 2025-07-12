"""DSPy LLM wrapper that automatically captures all LLM calls for the hierarchical journal."""

import time
from typing import Any

import dspy

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class LoggingLM(dspy.LM):
    """Wrapper around DSPy LM that automatically logs all LLM calls."""

    def __init__(self, base_lm: dspy.LM, hierarchical_logger: Any) -> None:
        """Initialize the logging wrapper."""
        # Copy all attributes from base LM
        super().__init__(model=base_lm.model, **getattr(base_lm, "kwargs", {}))

        # Store the base LM and logger
        self.base_lm = base_lm
        self.hierarchical_logger = hierarchical_logger

        # Track current module context
        self._current_brain = "unknown"
        self._current_module = "unknown"
        self._current_exec_id: str | None = None

        logger.info(f"Created LoggingLM wrapper for {base_lm.model}")

    def set_context(self, brain_name: str, module_name: str, exec_id: str) -> None:
        """Set the current execution context."""
        self._current_brain = brain_name
        self._current_module = module_name
        self._current_exec_id = exec_id

    def generate(self, prompt: str, **kwargs: Any) -> Any:
        """Generate response and log the call."""
        start_time = time.time()

        try:
            # Call the base LM
            response = self.base_lm.generate(prompt, **kwargs)

            # Calculate duration
            duration_ms = int((time.time() - start_time) * 1000)

            # Extract response text and tokens
            if hasattr(response, "completions") and response.completions:
                response_text = response.completions[0].text
            elif hasattr(response, "text"):
                response_text = response.text
            else:
                response_text = str(response)

            # Extract token usage
            tokens = {}
            if hasattr(response, "usage"):
                if hasattr(response.usage, "prompt_tokens"):
                    tokens["prompt"] = response.usage.prompt_tokens
                if hasattr(response.usage, "completion_tokens"):
                    tokens["completion"] = response.usage.completion_tokens
                if hasattr(response.usage, "total_tokens"):
                    tokens["total"] = response.usage.total_tokens

            # Log to hierarchical logger if available
            if (
                hasattr(self.hierarchical_logger, "log_llm_call")
                and self._current_exec_id
            ):
                self.hierarchical_logger.log_llm_call(
                    brain_name=self._current_brain,
                    model=self.model,
                    module_name=self._current_module,
                    prompt=prompt,
                    response=response_text,
                    temperature=kwargs.get("temperature", 0.0),
                    max_tokens=kwargs.get("max_tokens"),
                    tokens_used=tokens,
                    duration_ms=duration_ms,
                )

                # Also add to current execution if hierarchical logger supports it
                if hasattr(self.hierarchical_logger, "add_llm_call"):
                    self.hierarchical_logger.add_llm_call(
                        exec_id=self._current_exec_id,
                        model=self.model,
                        prompt=prompt,
                        response=response_text,
                        tokens=tokens,
                        temperature=kwargs.get("temperature", 0.0),
                        duration_ms=duration_ms,
                    )

            return response

        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)

            # Log error
            if (
                hasattr(self.hierarchical_logger, "log_llm_call")
                and self._current_exec_id
            ):
                self.hierarchical_logger.log_llm_call(
                    brain_name=self._current_brain,
                    model=self.model,
                    module_name=self._current_module,
                    prompt=prompt,
                    response="",
                    error=str(e),
                    duration_ms=duration_ms,
                )

                if hasattr(self.hierarchical_logger, "add_llm_call"):
                    self.hierarchical_logger.add_llm_call(
                        exec_id=self._current_exec_id,
                        model=self.model,
                        prompt=prompt,
                        response=f"ERROR: {str(e)}",
                        duration_ms=duration_ms,
                    )

            raise

    def __getattr__(self, name: str) -> Any:
        """Delegate any other method calls to the base LM."""
        return getattr(self.base_lm, name)


class DSPyLoggingContext:
    """Context manager that sets up DSPy with logging LM wrapper."""

    def __init__(
        self,
        base_lm: dspy.LM,
        hierarchical_logger: Any,
        brain_name: str,
        module_name: str,
        exec_id: str,
    ):
        self.base_lm = base_lm
        self.hierarchical_logger = hierarchical_logger
        self.brain_name = brain_name
        self.module_name = module_name
        self.exec_id = exec_id
        self.logging_lm: LoggingLM | None = None
        self.original_lm: dspy.LM | None = None

    def __enter__(self) -> LoggingLM:
        """Set up the logging LM wrapper."""
        self.logging_lm = LoggingLM(self.base_lm, self.hierarchical_logger)
        self.logging_lm.set_context(self.brain_name, self.module_name, self.exec_id)

        # Store original LM and set new one
        self.original_lm = dspy.settings.lm
        dspy.settings.configure(lm=self.logging_lm)

        return self.logging_lm

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Restore original LM."""
        if self.original_lm:
            dspy.settings.configure(lm=self.original_lm)


def create_logging_lm(base_lm: dspy.LM, hierarchical_logger: Any) -> LoggingLM:
    """Create a logging wrapper for a DSPy LM."""
    return LoggingLM(base_lm, hierarchical_logger)
