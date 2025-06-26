"""
Tests for the comprehensive logging system.
"""

import logging
import tempfile
from pathlib import Path

import pytest
import structlog

from mindswarm.core.logging import (
    AgentNarrativeLogger,
    ComponentType,
    EnhancedLogMessage,
    LogLevel,
    LogMessage,
    LogSource,
    OperationLogger,
    get_component_logger,
    get_logger,
    get_narrative_logger,
    log_event,
    setup_logging,
)


class TestBasicLogging:
    """Test basic logging functionality."""
    
    def test_setup_logging_defaults(self):
        """Test setting up logging with defaults."""
        log_paths = setup_logging()
        assert log_paths == {}  # No file logging by default
        
    def test_setup_logging_with_files(self):
        """Test setting up logging with file output."""
        with tempfile.TemporaryDirectory() as tmpdir:
            log_paths = setup_logging(
                log_dir=tmpdir,
                enable_file_logging=True,
                console=False
            )
            
            assert len(log_paths) == 4
            assert "server" in log_paths
            assert "agent" in log_paths
            assert "tool" in log_paths
            assert "debug" in log_paths
            
            # Verify files exist
            for path in log_paths.values():
                assert Path(path).exists()
    
    def test_get_logger(self):
        """Test getting a basic logger."""
        logger = get_logger("test.module")
        # Structlog returns different types based on configuration
        assert hasattr(logger, 'info')
        assert hasattr(logger, 'debug')
        assert hasattr(logger, 'error')
        
        # Test with context
        logger_with_context = get_logger("test.module", request_id="123")
        assert hasattr(logger_with_context, 'info')
    
    def test_get_component_logger(self):
        """Test getting a component-specific logger."""
        logger = get_component_logger("agent", "agent-99", project_id="test")
        # Verify it's a working logger
        assert hasattr(logger, 'info')
        assert hasattr(logger, 'debug')
        assert hasattr(logger, 'error')


class TestStructuredLogging:
    """Test structured logging features."""
    
    def test_log_message(self):
        """Test creating and converting log messages."""
        msg = LogMessage(
            level=LogLevel.INFO,
            component=ComponentType.AGENT,
            action="process",
            event_summary="Processing task"
        )
        
        data = msg.to_dict()
        assert data["level"] == "INFO"
        assert data["component"] == "agent"
        assert data["action"] == "process"
        assert "timestamp" in data
    
    def test_enhanced_log_message(self):
        """Test enhanced log messages with additional context."""
        msg = EnhancedLogMessage(
            level=LogLevel.ERROR,
            component=ComponentType.TOOL,
            action="execute",
            event_summary="Tool failed",
            source=LogSource.AGENT,
            correlation_id="corr-123",
            agent_id="agent-99",
            tags=["error", "tool"],
            performance_metrics={"duration_ms": 500}
        )
        
        data = msg.to_dict()
        assert data["source"] == "agent"
        assert data["correlation_id"] == "corr-123"
        assert data["agent_id"] == "agent-99"
        assert data["tags"] == ["error", "tool"]
        assert data["performance_metrics"]["duration_ms"] == 500
    
    def test_operation_logger_success(self):
        """Test operation logger for successful operations."""
        logger = get_logger("test")
        
        with OperationLogger(logger, "test_op", ComponentType.SERVICE) as op:
            # Simulate successful operation
            pass
        
        assert op.success is True
    
    def test_operation_logger_failure(self):
        """Test operation logger for failed operations."""
        logger = get_logger("test")
        
        try:
            with OperationLogger(logger, "failing_op", ComponentType.TOOL) as op:
                raise ValueError("Test error")
        except ValueError:
            pass
        
        assert op.success is False


class TestNarrativeLogging:
    """Test narrative logging functionality."""
    
    def test_narrative_logger_creation(self):
        """Test creating a narrative logger."""
        with tempfile.TemporaryDirectory() as tmpdir:
            narrator = AgentNarrativeLogger(log_dir=tmpdir)
            assert narrator.log_dir == Path(tmpdir)
            assert narrator.log_dir.exists()
    
    def test_narrative_logging_methods(self):
        """Test various narrative logging methods."""
        with tempfile.TemporaryDirectory() as tmpdir:
            narrator = AgentNarrativeLogger(log_dir=tmpdir)
            
            # Test various logging methods
            narrator.log_agent_awakening("agent-1", "Test Agent", "You have mail")
            narrator.log_agent_thinking("agent-1", "Processing the request...")
            narrator.log_agent_monologue("agent-1", "I understand what needs to be done")
            
            narrator.log_mail_received(
                "agent-1",
                "user@external.local.mindswarm.ltngt.ai",
                "Test Subject",
                "Test content"
            )
            
            narrator.log_tool_use(
                "agent-1",
                "read_file",
                "checking config",
                {"path": "config.yml"}
            )
            
            narrator.log_tool_result("agent-1", "read_file", True, "File contents")
            
            narrator.log_agent_state_change("agent-1", "IDLE", "ACTIVE", "Processing mail")
            
            narrator.log_agent_sleeping("agent-1", "Task completed")
            
            # Verify log file was created
            log_files = list(Path(tmpdir).glob("*.narrative.log"))
            assert len(log_files) == 1
            
            # Close the logger
            narrator.close()
    
    def test_narrative_logger_singleton(self):
        """Test that get_narrative_logger returns a singleton."""
        logger1 = get_narrative_logger()
        logger2 = get_narrative_logger()
        assert logger1 is logger2
    
    def test_narrative_log_content(self):
        """Test the content of narrative logs."""
        with tempfile.TemporaryDirectory() as tmpdir:
            narrator = AgentNarrativeLogger(log_dir=tmpdir)
            
            # Log some events
            narrator.log_agent_awakening("test-agent", "Test Agent", "Starting up")
            narrator.log_agent_thinking("test-agent", "What should I do?")
            narrator.log_tool_use("test-agent", "send_mail", "", {
                "to": "user@example.com",
                "subject": "Hello",
                "body": "Test message"
            })
            
            narrator.close()
            
            # Read the log file
            log_files = list(Path(tmpdir).glob("*.narrative.log"))
            assert len(log_files) == 1
            
            content = log_files[0].read_text()
            assert "=== Agent Narrative Log ===" in content
            assert "💡 I'm awake! Starting up" in content
            assert "🤔 What should I do?" in content
            assert "🛠️ Sending mail to 'user@example.com'" in content
            assert "Subject: Hello" in content


class TestLogEvent:
    """Test log_event function."""
    
    def test_log_event_basic(self):
        """Test logging a basic event."""
        msg = LogMessage(
            level=LogLevel.INFO,
            component=ComponentType.SERVER,
            action="start",
            event_summary="Server starting"
        )
        
        # Should not raise
        log_event(msg, "test.logger")
    
    def test_log_event_with_details(self):
        """Test logging an event with details."""
        msg = LogMessage(
            level=LogLevel.DEBUG,
            component=ComponentType.AGENT,
            action="process",
            event_summary="Processing request",
            event_id="evt-123",
            duration_ms=150,
            details={"request_type": "mail", "priority": "high"}
        )
        
        # Should not raise
        log_event(msg)