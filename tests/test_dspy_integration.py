"""Comprehensive test suite for DSPy integration with Mind-Swarm."""

import os
from unittest.mock import MagicMock, Mock, patch

import dspy
import pytest

from mind_swarm.dspy_integration.adapters.openrouter import OpenRouterAdapter
from mind_swarm.dspy_integration.core.base import DSPyModule, DSPySignature
from mind_swarm.dspy_integration.core.config import DSPyConfig, OptimizationConfig
from mind_swarm.dspy_integration.core.metrics import (
    ContextRelevanceMetric,
    CoordinationEfficiencyMetric,
    MetricResult,
    MindSwarmMetric,
    TaskCompletionMetric,
)


class TestDSPySignature:
    """Test DSPySignature class."""

    def test_signature_creation(self):
        """Test creating a DSPy signature."""
        sig = DSPySignature(
            input_fields={"query": "User query", "context": "Relevant context"},
            output_fields={"response": "Agent response"},
        )

        assert sig.to_dspy_signature() == "query, context -> response"
        assert sig.get_field_descriptions()["query"] == "User query"
        assert sig.get_field_descriptions()["response"] == "Agent response"

    def test_empty_signature(self):
        """Test creating an empty signature."""
        sig = DSPySignature()
        assert sig.to_dspy_signature() == " -> "
        assert sig.get_field_descriptions() == {}


class TestDSPyModule:
    """Test DSPyModule base class."""

    class SimpleDSPyModule(DSPyModule):
        """Simple test implementation of DSPyModule."""

        def build_module(self) -> dspy.Module:
            """Build a simple DSPy predict module."""
            return dspy.Predict("question -> answer")

    def test_module_initialization(self):
        """Test module initialization."""
        module = self.SimpleDSPyModule()
        assert module._dspy_module is None
        assert not module.is_compiled

    def test_module_forward(self):
        """Test module forward pass."""
        module = self.SimpleDSPyModule()

        # Mock the dspy.Predict behavior
        with patch("dspy.Predict") as mock_predict:
            mock_instance = MagicMock()
            mock_instance.return_value = {"answer": "42"}
            mock_predict.return_value = mock_instance

            result = module.forward(question="What is the answer?")
            assert result == {"answer": "42"}
            assert module._dspy_module is not None

    def test_module_save_load(self, tmp_path):
        """Test saving and loading a compiled module."""
        module = self.SimpleDSPyModule()
        # Use a simple dict instead of Mock for pickling
        module._dspy_module = {"type": "test_module", "compiled": True}
        module._compiled = True

        # Save module
        save_path = tmp_path / "test_module.pkl"
        module.save(str(save_path))
        assert save_path.exists()

        # Load module
        loaded_module = self.SimpleDSPyModule.load(str(save_path))
        assert loaded_module.is_compiled
        assert loaded_module._dspy_module is not None
        assert loaded_module._dspy_module["type"] == "test_module"

    def test_module_save_not_compiled(self, tmp_path):
        """Test that saving an uncompiled module raises an error."""
        module = self.SimpleDSPyModule()
        save_path = tmp_path / "test_module.pkl"

        with pytest.raises(ValueError, match="Module must be compiled before saving"):
            module.save(str(save_path))


class TestDSPyConfig:
    """Test DSPyConfig class."""

    def test_default_config(self):
        """Test default configuration values."""
        config = DSPyConfig()

        assert config.model_provider == "openrouter"
        assert config.model_name == "google/gemini-2.0-flash-001"
        assert config.api_base == "https://openrouter.ai/api/v1"
        assert config.optimization_cache_dir == "/tmp/mindswarm/dspy_cache"
        assert config.enable_hot_reload is True

    def test_config_from_env(self):
        """Test loading configuration from environment variables."""
        with patch.dict(
            os.environ,
            {
                "DSPY_MODEL_NAME": "test-model",
                "DSPY_API_KEY": "test-key",
                "DSPY_ENABLE_HOT_RELOAD": "false",
            },
        ):
            config = DSPyConfig()
            assert config.model_name == "test-model"
            assert config.api_key == "test-key"
            assert config.enable_hot_reload is False

    def test_optimization_config(self):
        """Test OptimizationConfig."""
        opt_config = OptimizationConfig()

        assert opt_config.optimizer_type == "MIPROv2"
        assert opt_config.metric_weights["task_completion"] == 0.4
        assert opt_config.min_examples == 10
        assert opt_config.validation_split == 0.2


class TestMetrics:
    """Test metric classes."""

    def test_task_completion_metric(self):
        """Test TaskCompletionMetric."""
        metric = TaskCompletionMetric()

        # Create test example and prediction
        example = Mock()
        example.expected_outputs = ["output1", "output2"]
        example.output_format = "dict"
        example.expected_content = "test content"

        prediction = {"output1": "value1", "output2": "value2"}

        result = metric.evaluate(example, prediction)

        assert isinstance(result, MetricResult)
        assert 0 <= result.score <= 1
        assert "completeness" in result.sub_scores
        assert "format_correctness" in result.sub_scores
        assert result.sub_scores["completeness"] == 1.0  # All outputs present
        assert result.sub_scores["format_correctness"] == 1.0  # Dict format correct

    def test_context_relevance_metric(self):
        """Test ContextRelevanceMetric."""
        metric = ContextRelevanceMetric()

        example = Mock()
        example.context = ["This is important context about agents"]
        example.relevant_topics = ["agents", "context"]

        prediction = "The agents use the provided context effectively"

        result = metric.evaluate(example, prediction)

        assert isinstance(result, MetricResult)
        assert 0 <= result.score <= 1
        assert "context_utilization" in result.sub_scores
        assert "topic_relevance" in result.sub_scores
        assert result.sub_scores["topic_relevance"] == 1.0  # Both topics mentioned

    def test_coordination_efficiency_metric(self):
        """Test CoordinationEfficiencyMetric."""
        metric = CoordinationEfficiencyMetric()

        example = Mock()
        example.expected_handoffs = ["agent1 to agent2"]
        example.agent_capabilities = {
            "agent1": ["coding", "testing"],
            "agent2": ["review", "documentation"],
        }

        prediction = {
            "communications": [
                {"to": "agent2", "subject": "Task", "body": "Please review"},
            ],
            "task_assignments": {"coding task": "agent1", "review task": "agent2"},
        }

        result = metric.evaluate(example, prediction)

        assert isinstance(result, MetricResult)
        assert 0 <= result.score <= 1
        assert "communication_clarity" in result.sub_scores
        assert "task_distribution" in result.sub_scores
        assert result.sub_scores["communication_clarity"] == 1.0  # All fields present

    def test_mindswarm_composite_metric(self):
        """Test MindSwarmMetric composite metric."""
        metric = MindSwarmMetric()

        example = Mock()
        example.expected_outputs = ["output"]
        example.output_format = "str"
        example.context = []  # Add missing attributes
        example.relevant_topics = []  # Add missing attributes
        example.expected_handoffs = []
        example.agent_capabilities = {}

        prediction = "output"

        score = metric(example, prediction)

        assert isinstance(score, float)
        assert 0 <= score <= 1

        # Test detailed evaluation
        detailed = metric.detailed_evaluation(example, prediction)

        assert "task_completion" in detailed
        assert "context_relevance" in detailed
        assert "coordination_efficiency" in detailed

        for _, result in detailed.items():
            assert isinstance(result, MetricResult)


class TestOpenRouterAdapter:
    """Test OpenRouterAdapter class."""

    def test_adapter_initialization(self):
        """Test adapter initialization."""
        adapter = OpenRouterAdapter()

        assert adapter.config.model_provider == "openrouter"
        assert not adapter._configured
        assert adapter._lm is None

    def test_adapter_configuration(self):
        """Test adapter configuration."""
        adapter = OpenRouterAdapter()

        with patch("dspy.LM") as mock_lm_class:
            mock_lm = Mock()
            mock_lm_class.return_value = mock_lm

            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
                adapter.configure()

                assert adapter._configured
                assert adapter._lm is not None
                mock_lm_class.assert_called_once()

    def test_adapter_configuration_no_key(self):
        """Test that configuration fails without API key."""
        adapter = OpenRouterAdapter()

        with patch.dict(os.environ, {}, clear=True):
            config = DSPyConfig(api_key=None)
            adapter = OpenRouterAdapter(config)

            with pytest.raises(ValueError, match="OpenRouter API key not found"):
                adapter.configure()

    def test_get_available_models(self):
        """Test getting available models."""
        models = OpenRouterAdapter.get_available_models()

        assert isinstance(models, list)
        assert len(models) > 0
        assert "google/gemini-2.0-flash-001" in models

    def test_create_optimizer(self):
        """Test creating an optimizer."""
        adapter = OpenRouterAdapter()

        with patch("dspy.configure"):
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
                # Mock the optimizer classes
                with patch("dspy.teleprompt.MIPROv2") as mock_mipro:
                    mock_optimizer = Mock()
                    mock_mipro.return_value = mock_optimizer

                    optimizer = adapter.create_optimizer("MIPROv2", num_trials=10)

                    assert optimizer is not None
                    mock_mipro.assert_called_once()

    def test_create_optimizer_invalid_type(self):
        """Test creating an optimizer with invalid type."""
        adapter = OpenRouterAdapter()

        with patch("dspy.configure"):
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
                with pytest.raises(ValueError, match="Unknown optimizer type"):
                    adapter.create_optimizer("InvalidOptimizer")

    def test_estimate_optimization_cost(self):
        """Test optimization cost estimation."""
        adapter = OpenRouterAdapter()

        cost_estimate = adapter.estimate_optimization_cost(
            num_examples=100, num_trials=20, avg_input_tokens=500, avg_output_tokens=200
        )

        assert "estimated_api_calls" in cost_estimate
        assert "estimated_total_cost_usd" in cost_estimate
        assert cost_estimate["estimated_api_calls"] > 0
        assert cost_estimate["estimated_total_cost_usd"] > 0

    def test_test_connection(self):
        """Test connection testing."""
        adapter = OpenRouterAdapter()

        with patch("dspy.LM") as mock_lm_class:
            mock_lm = Mock()
            mock_lm.return_value = "OK, connection successful"
            mock_lm_class.return_value = mock_lm

            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
                result = adapter.test_connection()
                assert result is True

    def test_get_model_info(self):
        """Test getting model information."""
        adapter = OpenRouterAdapter()

        info = adapter.get_model_info()

        assert info["provider"] == "openrouter"
        assert info["model"] == "google/gemini-2.0-flash-001"
        assert info["configured"] is False

        # After configuration
        with patch("dspy.LM"):
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
                adapter.configure()
                info = adapter.get_model_info()
                assert info["configured"] is True


class TestIntegration:
    """Integration tests for DSPy components."""

    def test_full_optimization_flow(self, tmp_path):
        """Test a complete optimization flow."""
        # This is a simplified integration test
        # In a real scenario, we'd use actual DSPy operations

        # 1. Create adapter and configure
        adapter = OpenRouterAdapter()

        with patch("dspy.LM"):
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-key"}):
                adapter.configure()

        # 2. Create a module
        class TestModule(DSPyModule):
            def build_module(self):
                return dspy.Predict("question -> answer")

        module = TestModule()

        # 3. Create metric (used by optimizer internally)
        # metric = MindSwarmMetric()

        # 4. Create training data
        trainset = [
            dspy.Example(
                question="What is Mind-Swarm?", answer="A multi-agent AI system"
            ).with_inputs("question")
        ]

        # 5. Mock optimization
        with patch("dspy.teleprompt.BootstrapFewShot") as mock_optimizer_class:
            mock_optimizer = Mock()
            mock_compiled = Mock()
            mock_optimizer.compile.return_value = mock_compiled
            mock_optimizer_class.return_value = mock_optimizer

            optimizer = adapter.create_optimizer("BootstrapFewShot")
            module.compile(optimizer, trainset)

            # Verify compilation was called
            mock_optimizer.compile.assert_called_once()

        # 6. Save and load module
        save_path = tmp_path / "optimized_module.pkl"
        module._compiled = True  # Mark as compiled for test
        # Use a simple dict instead of Mock for pickling
        module._dspy_module = {
            "type": "compiled_test_module",
            "trainset": len(trainset),
        }

        module.save(str(save_path))
        loaded_module = TestModule.load(str(save_path))

        assert loaded_module.is_compiled
        assert loaded_module._dspy_module["type"] == "compiled_test_module"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
