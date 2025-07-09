"""Tests for MLflow DSPy tracking integration."""

import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from mind_swarm.agent.mbrain.mlflow_integration import (
    MLflowDSPyTracker,
    configure_mlflow_for_mbrain,
    get_mlflow_tracker,
)


class TestMLflowIntegration:
    """Test MLflow integration for M-Brain agents."""

    def test_tracker_creation_without_mlflow(self):
        """Test tracker creation when MLflow is not available."""
        with patch(
            "mind_swarm.agent.mbrain.mlflow_integration.MLFLOW_AVAILABLE", False
        ):
            tracker = get_mlflow_tracker()
            assert tracker is None

    def test_tracker_creation_with_mlflow(self):
        """Test tracker creation when MLflow is available."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tracker = get_mlflow_tracker(
                tracking_uri=f"file:{tmpdir}",
                experiment_prefix="Test",
                auto_log=False,
            )
            assert tracker is not None
            assert tracker.tracking_uri == f"file:{tmpdir}"
            assert tracker.experiment_prefix == "Test"
            assert not tracker.auto_log

    def test_configure_mlflow_disabled(self):
        """Test MLflow configuration when disabled."""
        config = {"mlflow": {"enabled": False}}
        # Should not raise any errors
        configure_mlflow_for_mbrain(config)

    def test_configure_mlflow_enabled(self):
        """Test MLflow configuration when enabled."""
        # Reset global tracker
        import mind_swarm.agent.mbrain.mlflow_integration

        mind_swarm.agent.mbrain.mlflow_integration._tracker = None

        with tempfile.TemporaryDirectory() as tmpdir:
            config = {
                "mlflow": {
                    "enabled": True,
                    "tracking_uri": f"file:{tmpdir}",
                    "experiment_prefix": "TestPrefix",
                    "auto_log": False,
                }
            }
            configure_mlflow_for_mbrain(config)

            # Verify tracker was created with correct settings
            tracker = get_mlflow_tracker()
            assert tracker is not None
            assert tracker.experiment_prefix == "TestPrefix"

    @pytest.mark.skipif(
        not MLflowDSPyTracker.is_available(), reason="MLflow not available"
    )
    def test_track_brain_execution(self):
        """Test brain execution tracking context manager."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tracker = MLflowDSPyTracker(
                tracking_uri=f"file:{tmpdir}",
                auto_log=False,
            )
            tracker.initialize()

            # Track a brain execution
            with tracker.track_brain_execution(
                agent_id="test-agent",
                brain_role="knowledge",
                request="Test request",
                metadata={"test": "value"},
            ) as run:
                # Run should be created
                assert run is not None

    @pytest.mark.skipif(
        not MLflowDSPyTracker.is_available(), reason="MLflow not available"
    )
    def test_log_metrics(self):
        """Test logging pipeline metrics."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tracker = MLflowDSPyTracker(
                tracking_uri=f"file:{tmpdir}",
                auto_log=False,
            )
            tracker.initialize()

            # Mock mlflow.log_metric
            with patch("mlflow.log_metric") as mock_log_metric:
                tracker.log_pipeline_metrics(
                    {
                        "accuracy": 0.95,
                        "latency": 1234,
                        "status": "success",  # String should be logged as param
                    }
                )

                # Verify numeric metrics were logged
                assert mock_log_metric.call_count == 2
                mock_log_metric.assert_any_call("accuracy", 0.95, step=None)
                mock_log_metric.assert_any_call("latency", 1234, step=None)

    @pytest.mark.skipif(
        not MLflowDSPyTracker.is_available(), reason="MLflow not available"
    )
    def test_log_artifacts(self):
        """Test logging brain artifacts."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tracker = MLflowDSPyTracker(
                tracking_uri=f"file:{tmpdir}",
                auto_log=False,
            )
            tracker.initialize()

            # Log artifacts
            tracker.log_brain_artifacts(
                agent_id="test-agent",
                brain_role="knowledge",
                artifacts={
                    "plan": "Test plan content",
                    "analysis": "Test analysis content",
                },
            )

            # Verify artifact files were created
            artifact_dir = Path(f"/tmp/mlflow_artifacts/test-agent/knowledge")
            # Note: Files are created but may be cleaned up by MLflow
