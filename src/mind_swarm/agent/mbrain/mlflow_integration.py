"""
MLflow integration for DSPy pipeline tracing in M-Brain architecture.

This module provides MLflow tracking capabilities for understanding DSPy pipeline
execution within the M-Brain system. It integrates with the narrative logging
to provide comprehensive visibility into brain operations.
"""

import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)

# MLflow is optional - gracefully handle if not installed
try:
    import mlflow
    import mlflow.dspy

    MLFLOW_AVAILABLE = True
except ImportError:
    MLFLOW_AVAILABLE = False
    logger.info("MLflow not available - DSPy tracing disabled")


class MLflowDSPyTracker:
    """Manages MLflow tracking for DSPy pipelines in M-Brain agents."""

    def __init__(
        self,
        tracking_uri: str | None = None,
        experiment_prefix: str = "DSPy_MBrain",
        auto_log: bool = True,
    ):
        """Initialize MLflow DSPy tracker.

        Args:
            tracking_uri: MLflow tracking server URI (default: local file)
            experiment_prefix: Prefix for experiment names
            auto_log: Whether to enable automatic DSPy logging
        """
        self.tracking_uri = tracking_uri or os.getenv(
            "MLFLOW_TRACKING_URI", "file:./mlruns"
        )
        self.experiment_prefix = experiment_prefix
        self.auto_log = auto_log
        self._initialized = False

    def initialize(self) -> bool:
        """Initialize MLflow tracking."""
        if not MLFLOW_AVAILABLE:
            return False

        try:
            # Set tracking URI
            mlflow.set_tracking_uri(self.tracking_uri)

            # Enable DSPy autologging if requested
            if self.auto_log:
                mlflow.dspy.autolog()
                logger.info(
                    f"MLflow DSPy autolog enabled, tracking to: {self.tracking_uri}"
                )

            self._initialized = True
            return True

        except Exception as e:
            logger.warning(f"Failed to initialize MLflow: {e}")
            return False

    def set_experiment(self, agent_id: str, brain_role: str) -> None:
        """Set MLflow experiment for a specific brain.

        Args:
            agent_id: The agent identifier
            brain_role: The brain role (knowledge/doer)
        """
        if not MLFLOW_AVAILABLE or not self._initialized:
            return

        experiment_name = f"{self.experiment_prefix}/{agent_id}/{brain_role}"
        try:
            mlflow.set_experiment(experiment_name)
            logger.debug(f"Set MLflow experiment: {experiment_name}")
        except Exception as e:
            logger.warning(f"Failed to set MLflow experiment: {e}")

    @contextmanager
    def track_brain_execution(
        self,
        agent_id: str,
        brain_role: str,
        request: str,
        metadata: dict[str, Any] | None = None,
    ) -> Any:
        """Context manager for tracking brain execution.

        Args:
            agent_id: The agent identifier
            brain_role: The brain role (knowledge/doer)
            request: The request being processed
            metadata: Additional metadata to log

        Yields:
            The active MLflow run or None
        """
        if not MLFLOW_AVAILABLE or not self._initialized:
            yield None
            return

        # Set experiment
        self.set_experiment(agent_id, brain_role)

        try:
            # Start MLflow run
            with mlflow.start_run() as run:
                # Log parameters
                mlflow.log_param("agent_id", agent_id)
                mlflow.log_param("brain_role", brain_role)
                mlflow.log_param("request_preview", request[:200])  # First 200 chars

                # Log metadata if provided
                if metadata:
                    for key, value in metadata.items():
                        try:
                            mlflow.log_param(f"meta_{key}", str(value)[:250])
                        except Exception:
                            pass  # Skip problematic metadata

                yield run

        except Exception as e:
            logger.warning(f"MLflow tracking error: {e}")
            yield None

    def log_pipeline_metrics(
        self,
        metrics: dict[str, Any],
        step: int | None = None,
    ) -> None:
        """Log pipeline execution metrics.

        Args:
            metrics: Dictionary of metrics to log
            step: Optional step number for time series
        """
        if not MLFLOW_AVAILABLE or not self._initialized:
            return

        try:
            for key, value in metrics.items():
                if isinstance(value, int | float):
                    mlflow.log_metric(key, value, step=step)
                elif isinstance(value, str):
                    mlflow.log_param(key, value[:250])  # Truncate long strings
        except Exception as e:
            logger.debug(f"Failed to log metrics: {e}")

    def log_brain_artifacts(
        self,
        agent_id: str,
        brain_role: str,
        artifacts: dict[str, str],
    ) -> None:
        """Log brain artifacts (plans, analysis, etc).

        Args:
            agent_id: The agent identifier
            brain_role: The brain role
            artifacts: Dictionary of artifact_name -> content
        """
        if not MLFLOW_AVAILABLE or not self._initialized:
            return

        try:
            # Create temporary directory for artifacts
            temp_dir = tempfile.gettempdir()
            artifact_dir = Path(temp_dir) / "mlflow_artifacts" / agent_id / brain_role
            artifact_dir.mkdir(parents=True, exist_ok=True)

            # Write artifacts
            for name, content in artifacts.items():
                artifact_path = artifact_dir / f"{name}.txt"
                artifact_path.write_text(content)

            # Log artifacts directory
            mlflow.log_artifacts(str(artifact_dir))

        except Exception as e:
            logger.debug(f"Failed to log artifacts: {e}")

    @staticmethod
    def is_available() -> bool:
        """Check if MLflow is available."""
        return MLFLOW_AVAILABLE


# Global tracker instance
_tracker: MLflowDSPyTracker | None = None


def get_mlflow_tracker(
    tracking_uri: str | None = None,
    experiment_prefix: str = "DSPy_MBrain",
    auto_log: bool = True,
) -> MLflowDSPyTracker | None:
    """Get or create the global MLflow tracker.

    Args:
        tracking_uri: MLflow tracking server URI
        experiment_prefix: Prefix for experiment names
        auto_log: Whether to enable automatic DSPy logging

    Returns:
        MLflowDSPyTracker instance or None if MLflow not available
    """
    global _tracker

    if not MLFLOW_AVAILABLE:
        return None

    if _tracker is None:
        _tracker = MLflowDSPyTracker(
            tracking_uri=tracking_uri,
            experiment_prefix=experiment_prefix,
            auto_log=auto_log,
        )
        _tracker.initialize()

    return _tracker


def configure_mlflow_for_mbrain(config: dict[str, Any]) -> None:
    """Configure MLflow for M-Brain agents based on config.

    Args:
        config: Configuration dictionary with MLflow settings
    """
    if not MLFLOW_AVAILABLE:
        return

    mlflow_config = config.get("mlflow", {})
    if not mlflow_config.get("enabled", False):
        return

    # Get or create tracker
    tracker = get_mlflow_tracker(
        tracking_uri=mlflow_config.get("tracking_uri"),
        experiment_prefix=mlflow_config.get("experiment_prefix", "DSPy_MBrain"),
        auto_log=mlflow_config.get("auto_log", True),
    )

    if tracker:
        logger.info("MLflow configured for M-Brain DSPy tracing")
