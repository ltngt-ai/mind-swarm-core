"""
Tests for core logging functionality.
"""

import pytest
import structlog
from mindswarm.core.logging import (
    setup_logging, 
    get_logger, 
    get_component_logger,
    log_operation
)


class TestCoreLogging:
    """Test core logging functionality."""
    
    def test_setup_logging_structured(self) -> None:
        """Test structured logging setup."""
        setup_logging(level="DEBUG", structured=True)
        logger = get_logger("test")
        # Verify logger has expected methods
        assert hasattr(logger, "info")
        assert hasattr(logger, "debug")
        assert hasattr(logger, "error")
        assert hasattr(logger, "warning")
    
    def test_setup_logging_console(self) -> None:
        """Test console logging setup.""" 
        setup_logging(level="INFO", structured=False)
        logger = get_logger("test")
        # Verify logger has expected methods
        assert hasattr(logger, "info")
        assert hasattr(logger, "debug")
        assert hasattr(logger, "error")
        assert hasattr(logger, "warning")
    
    def test_get_logger(self) -> None:
        """Test logger creation."""
        logger = get_logger("test.module")
        # Verify logger has expected methods
        assert hasattr(logger, "info")
        assert hasattr(logger, "debug")
        assert hasattr(logger, "error")
        assert hasattr(logger, "warning")
    
    def test_get_logger_with_context(self) -> None:
        """Test logger creation with context."""
        logger = get_logger("test.module", test_key="test_value")
        # Verify logger has expected methods
        assert hasattr(logger, "info")
        assert hasattr(logger, "debug")
        assert hasattr(logger, "error")
        assert hasattr(logger, "warning")
    
    def test_get_component_logger(self) -> None:
        """Test component logger creation."""
        logger = get_component_logger("agent", "test-agent-id")
        # Verify logger has expected methods
        assert hasattr(logger, "info")
        assert hasattr(logger, "debug")
        assert hasattr(logger, "error")
        assert hasattr(logger, "warning")
    
    def test_log_operation_success(self) -> None:
        """Test logging successful operation."""
        logger = get_logger("test")
        # Should not raise any exceptions
        log_operation(logger, "test_operation", True, duration_ms=100.5)
    
    def test_log_operation_failure(self) -> None:
        """Test logging failed operation."""
        logger = get_logger("test")
        # Should not raise any exceptions  
        log_operation(logger, "test_operation", False, error="Test error")