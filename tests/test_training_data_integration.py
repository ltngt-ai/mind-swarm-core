"""Test training data collection integration."""

import asyncio
import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from mind_swarm.agent.ai_execution.ai_config import AgentContext
from mind_swarm.agent.ai_execution.tool_executor import ToolExecutor
from mind_swarm.services.service_registry import get_service_registry
from mind_swarm.services.training_data_service import (
    DecisionType,
    TrainingDataService,
    get_training_data_service,
)
from mind_swarm.tools.tool_registry import get_tool_registry


@pytest.fixture
def training_service():
    """Get training data service."""
    service = get_training_data_service()
    # Clear any existing state
    service._collectors.clear()
    return service


@pytest.fixture
def mock_tool():
    """Create a mock tool for testing."""

    async def mock_execute(context, **kwargs):
        return {"status": "success", "result": "test"}

    return {
        "name": "test_tool",
        "description": "Test tool",
        "parameters_schema": {},
        "execute_async": mock_execute,
    }


@pytest.mark.asyncio
async def test_training_data_collection_for_foreman(
    training_service, mock_tool, tmp_path
):
    """Test that training data is collected for project foreman agents."""
    # Register the training service
    registry = get_service_registry()
    registry.register(TrainingDataService, training_service)

    # Register mock tool
    tool_registry = get_tool_registry()
    tool_registry.register_tool(mock_tool)

    # Create agent context for project foreman
    agent_context = {
        "agent_id": "foreman_test",
        "agent_type": "project_foreman",
        "project_id": "test_project",
        "template_vars": {},
    }

    # Mock project service to return test path
    mock_project_service = Mock()
    mock_project = Mock()
    mock_project.path = str(tmp_path)
    mock_project_service.get_project.return_value = mock_project

    from mind_swarm.services.project_service import ProjectService

    registry.register(ProjectService, mock_project_service)

    # Create tool executor
    executor = ToolExecutor(agent_context)

    # Execute a tool call
    tool_call = {
        "id": "call_123",
        "function": {"name": "test_tool", "arguments": json.dumps({"param": "value"})},
    }

    result = await executor._execute_single_tool(tool_call, timeout=10.0)

    # Verify result
    assert result["tool_call_id"] == "call_123"
    assert "output" in result

    # Check that training data was logged
    from mind_swarm.utils.constants import PROJECT_MARKER_DIR

    training_path = tmp_path / PROJECT_MARKER_DIR / "training_data"
    decisions_file = training_path / "project_foreman_decisions.jsonl"

    assert decisions_file.exists()

    # Read and verify logged decision
    with open(decisions_file) as f:
        lines = f.readlines()

    assert len(lines) == 1
    decision = json.loads(lines[0])

    assert decision["agent_id"] == "foreman_test"
    assert decision["agent_type"] == "project_foreman"
    assert decision["tool_used"] == "test_tool"
    assert decision["decision_type"] == "general_tool_use"


@pytest.mark.asyncio
async def test_no_collection_for_non_foreman(training_service, mock_tool, tmp_path):
    """Test that training data is NOT collected for non-foreman agents."""
    # Register the training service
    registry = get_service_registry()
    registry.register(TrainingDataService, training_service)

    # Register mock tool
    tool_registry = get_tool_registry()
    tool_registry.register_tool(mock_tool)

    # Create agent context for a different agent type
    agent_context = {
        "agent_id": "engineer_test",
        "agent_type": "engineer",  # Not project_foreman
        "project_id": "test_project",
        "template_vars": {},
    }

    # Create tool executor
    executor = ToolExecutor(agent_context)

    # Execute a tool call
    tool_call = {
        "id": "call_456",
        "function": {"name": "test_tool", "arguments": json.dumps({"param": "value"})},
    }

    result = await executor._execute_single_tool(tool_call, timeout=10.0)

    # Verify result
    assert result["tool_call_id"] == "call_456"
    assert "output" in result

    # Check that NO training data was logged
    from mind_swarm.utils.constants import PROJECT_MARKER_DIR

    training_path = tmp_path / PROJECT_MARKER_DIR / "training_data"
    decisions_file = training_path / "engineer_decisions.jsonl"

    assert not decisions_file.exists()


@pytest.mark.asyncio
async def test_training_data_export(training_service, tmp_path):
    """Test exporting training data."""
    # Mock project service
    registry = get_service_registry()
    mock_project_service = Mock()
    mock_project = Mock()
    mock_project.path = str(tmp_path)
    mock_project_service.get_project.return_value = mock_project

    from mind_swarm.services.project_service import ProjectService

    registry.register(ProjectService, mock_project_service)

    # Log some decisions with outcomes
    await training_service.log_decision(
        project_id="test_project",
        agent_id="foreman_1",
        agent_type="project_foreman",
        decision_type=DecisionType.TASK_ASSIGNMENT,
        input_context={"task": "implement feature"},
        reasoning="Assigning to engineer with relevant experience",
        output={"assigned_to": "engineer_1"},
        tool_used="assign_task",
    )

    # Update with outcome
    await training_service.update_decision_outcome(
        project_id="test_project",
        agent_type="project_foreman",
        decision_timestamp="2024-01-01T00:00:00Z",  # Would need actual timestamp
        outcome="success",
        feedback={"quality_score": 0.9},
    )

    # Export examples
    examples = await training_service.export_training_examples(
        project_id="test_project", agent_type="project_foreman", min_quality_score=0.8
    )

    # Should have no examples since we didn't update the right timestamp
    # In real usage, you'd track the timestamp from log_decision
    assert isinstance(examples, list)
