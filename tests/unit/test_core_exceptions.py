"""
Tests for core exception classes.
"""

import pytest
from mindswarm.core.exceptions import (
    MindSwarmError,
    ComponentError,
    ValidationError,
    RuntimeError,
    ConfigurationError,
    AuthenticationError,
    AuthorizationError,
)


class TestCoreExceptions:
    """Test core exception classes."""
    
    def test_mindswarm_error_basic(self) -> None:
        """Test basic MindSwarmError."""
        error = MindSwarmError("Test error message")
        assert str(error) == "Test error message"
        assert error.message == "Test error message"
        assert error.error_code is None
        assert error.details == {}
    
    def test_mindswarm_error_with_code(self) -> None:
        """Test MindSwarmError with error code."""
        error = MindSwarmError("Test error", error_code="TEST001")
        assert str(error) == "[TEST001] Test error"
        assert error.error_code == "TEST001"
    
    def test_mindswarm_error_with_details(self) -> None:
        """Test MindSwarmError with details."""
        details = {"key": "value", "number": 42}
        error = MindSwarmError("Test error", details=details)
        assert error.details == details
    
    def test_component_error(self) -> None:
        """Test ComponentError."""
        error = ComponentError(
            component_id="test-component",
            operation="load",
            message="Failed to load component"
        )
        expected = "Component 'test-component' load failed: Failed to load component"
        assert str(error) == expected
        assert error.component_id == "test-component"
        assert error.operation == "load"
    
    def test_component_error_with_code(self) -> None:
        """Test ComponentError with error code."""
        error = ComponentError(
            component_id="test-component",
            operation="load", 
            message="Failed to load",
            error_code="COMP001"
        )
        expected = "[COMP001] Component 'test-component' load failed: Failed to load"
        assert str(error) == expected
    
    def test_validation_error(self) -> None:
        """Test ValidationError."""
        error = ValidationError(
            field="name",
            value="",
            message="Name cannot be empty"
        )
        expected = "Validation failed for field 'name': Name cannot be empty"
        assert str(error) == expected
        assert error.field == "name"
        assert error.value == ""
    
    def test_validation_error_with_code(self) -> None:
        """Test ValidationError with error code."""
        error = ValidationError(
            field="email",
            value="invalid-email",
            message="Invalid email format",
            error_code="VAL001"
        )
        expected = "[VAL001] Validation failed for field 'email': Invalid email format"
        assert str(error) == expected
    
    def test_runtime_error(self) -> None:
        """Test RuntimeError."""
        error = RuntimeError("Runtime operation failed")
        assert isinstance(error, MindSwarmError)
        assert str(error) == "Runtime operation failed"
    
    def test_configuration_error(self) -> None:
        """Test ConfigurationError."""
        error = ConfigurationError("Invalid configuration")
        assert isinstance(error, MindSwarmError) 
        assert str(error) == "Invalid configuration"
    
    def test_authentication_error(self) -> None:
        """Test AuthenticationError."""
        error = AuthenticationError("Authentication failed")
        assert isinstance(error, MindSwarmError)
        assert str(error) == "Authentication failed"
    
    def test_authorization_error(self) -> None:
        """Test AuthorizationError."""
        error = AuthorizationError("Access denied")
        assert isinstance(error, MindSwarmError)
        assert str(error) == "Access denied"