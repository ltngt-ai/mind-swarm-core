"""Unit tests for AgentStateManager."""

from unittest.mock import MagicMock, patch

import pytest

from mindswarm.services.ai_execution.agent_state_manager import AgentStateManager
from mindswarm.services.ai_execution.ai_config import AgentContext


class TestAgentStateManager:
    """Test AgentStateManager functionality."""

    @pytest.fixture
    def agent_context(self):
        """Create a test agent context."""
        context: AgentContext = {
            "project_id": "test-project",
            "agent_id": "test-agent",
            "agent_name": "Test Agent",
            "agent_email": "agent@test.com",
            "user_email": "user@test.com",
            "task_id": "test-task",
            "template_vars": {},
        }
        return context

    @pytest.fixture
    def manager(self, agent_context):
        """Create an AgentStateManager instance."""
        return AgentStateManager(agent_context)

    @pytest.fixture
    def mock_narrative_logger(self):
        """Create a mock narrative logger."""
        logger = MagicMock()
        logger._write_line = MagicMock()
        return logger

    def test_extract_state_continue(self, manager):
        """Test extracting CONTINUE state from response."""
        response = "Here is my response. ~~__ AGENT_STATE: CONTINUE __~~"
        cleaned, state = manager.extract_agent_state(response)

        assert cleaned == "Here is my response."
        assert state == "CONTINUE"

    def test_extract_state_idle(self, manager):
        """Test extracting IDLE state from response."""
        response = "Task completed. ~~__ AGENT_STATE: IDLE __~~"
        cleaned, state = manager.extract_agent_state(response)

        assert cleaned == "Task completed."
        assert state == "IDLE"

    def test_extract_state_case_insensitive(self, manager):
        """Test state extraction is case insensitive."""
        response = "Response text ~~__ AGENT_STATE: continue __~~"
        cleaned, state = manager.extract_agent_state(response)

        assert cleaned == "Response text"
        assert state == "CONTINUE"  # Normalized to uppercase

    def test_extract_state_no_marker(self, manager):
        """Test response with no state marker defaults to IDLE."""
        response = "Just a regular response without state marker"
        cleaned, state = manager.extract_agent_state(response)

        assert cleaned == response
        assert state == "IDLE"

    def test_extract_state_empty_response(self, manager):
        """Test empty response defaults to IDLE."""
        cleaned, state = manager.extract_agent_state("")

        assert cleaned == ""
        assert state == "IDLE"

    def test_extract_state_short_response_no_warning(
        self, manager, mock_narrative_logger
    ):
        """Test short responses without state don't trigger warning."""
        with patch(
            "mindswarm.services.ai_execution.agent_state_manager.get_narrative_logger",
            return_value=mock_narrative_logger,
        ):
            response = "OK"  # Short response
            cleaned, state = manager.extract_agent_state(response)

        assert state == "IDLE"
        # Should not log warning for short response
        mock_narrative_logger._write_line.assert_not_called()

    def test_extract_state_long_response_warning(self, manager, mock_narrative_logger):
        """Test long responses without state trigger warning."""
        with patch(
            "mindswarm.services.ai_execution.agent_state_manager.get_narrative_logger",
            return_value=mock_narrative_logger,
        ):
            response = "This is a much longer response that should have included a state marker but didn't"
            cleaned, state = manager.extract_agent_state(response)

        assert state == "IDLE"
        # Should log warning for long response without state
        mock_narrative_logger._write_line.assert_called_once()
        call_args = mock_narrative_logger._write_line.call_args[0]
        assert "WARNING: No agent state marker found" in call_args[1]

    def test_update_response_with_state_text_response(
        self, manager, mock_narrative_logger
    ):
        """Test updating response data with extracted state."""
        response_data = {
            "response": "Doing work ~~__ AGENT_STATE: CONTINUE __~~",
            "other_field": "value",
        }
        result = {}

        with patch(
            "mindswarm.services.ai_execution.agent_state_manager.get_narrative_logger",
            return_value=mock_narrative_logger,
        ):
            manager.update_response_with_state(response_data, result, "TEST PREFIX")

        # Response should be cleaned
        assert response_data["response"] == "Doing work"
        assert response_data["agent_state"] == "CONTINUE"

        # Result should be updated
        assert result["response"] == "Doing work"
        assert result["agent_state"] == "CONTINUE"

        # Should log state to narrative
        mock_narrative_logger._write_line.assert_called_once()
        call_args = mock_narrative_logger._write_line.call_args[0]
        assert "Agent wants to CONTINUE" in call_args[1]

    def test_update_response_with_state_tool_only(self, manager):
        """Test updating response data for tool-only responses."""
        response_data = {
            "tool_calls": [{"id": "123"}],
            # No "response" field
        }
        result = {}

        manager.update_response_with_state(response_data, result, "TEST PREFIX")

        # Should default to IDLE for tool-only
        assert response_data["agent_state"] == "IDLE"
        assert result["agent_state"] == "IDLE"

    def test_log_state_continue(self, manager, mock_narrative_logger):
        """Test narrative logging for CONTINUE state."""
        with patch(
            "mindswarm.services.ai_execution.agent_state_manager.get_narrative_logger",
            return_value=mock_narrative_logger,
        ):
            manager._log_state_to_narrative("CONTINUE")

        mock_narrative_logger._write_line.assert_called_once()
        call_args = mock_narrative_logger._write_line.call_args[0]
        assert call_args[0] == "test-agent"  # agent_id
        assert "Agent wants to CONTINUE processing" in call_args[1]
        assert call_args[2] == "Test Agent"  # agent_name

    def test_log_state_idle(self, manager, mock_narrative_logger):
        """Test narrative logging for IDLE state."""
        with patch(
            "mindswarm.services.ai_execution.agent_state_manager.get_narrative_logger",
            return_value=mock_narrative_logger,
        ):
            manager._log_state_to_narrative("IDLE")

        mock_narrative_logger._write_line.assert_called_once()
        call_args = mock_narrative_logger._write_line.call_args[0]
        assert "Agent chose to go IDLE" in call_args[1]

    def test_multiple_state_markers(self, manager):
        """Test handling multiple state markers (uses first one)."""
        response = (
            "First ~~__ AGENT_STATE: CONTINUE __~~ then ~~__ AGENT_STATE: IDLE __~~"
        )
        cleaned, state = manager.extract_agent_state(response)

        # Should use first marker and remove all markers
        assert "AGENT_STATE" not in cleaned
        assert state == "CONTINUE"

    def test_malformed_state_marker(self, manager):
        """Test handling malformed state markers."""
        response = "Response with ~~__ AGENT_STATE: INVALID __~~ marker"
        cleaned, state = manager.extract_agent_state(response)

        # Invalid state should be ignored
        assert cleaned == response  # Not cleaned since pattern doesn't match
        assert state == "IDLE"  # Default

    def test_state_marker_with_extra_whitespace(self, manager):
        """Test state marker with extra whitespace."""
        response = "Response ~~__  AGENT_STATE:  CONTINUE  __~~"
        cleaned, state = manager.extract_agent_state(response)

        # Should still match and extract
        assert cleaned == "Response"
        assert state == "CONTINUE"

    def test_agent_context_fallback(self, manager, mock_narrative_logger):
        """Test handling missing agent context fields."""
        # Create manager with minimal context
        minimal_context: AgentContext = {
            "project_id": "proj",
            "agent_id": "agent",
        }
        manager = AgentStateManager(minimal_context)

        with patch(
            "mindswarm.services.ai_execution.agent_state_manager.get_narrative_logger",
            return_value=mock_narrative_logger,
        ):
            manager._log_state_to_narrative("IDLE")

        # Should still work with minimal context
        call_args = mock_narrative_logger._write_line.call_args[0]
        assert call_args[0] == "agent"
        assert call_args[2] is None  # No agent_name
