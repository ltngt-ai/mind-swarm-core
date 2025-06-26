"""
Core exception classes for MindSwarm engine.
"""

from typing import Any, Dict, Optional


class MindSwarmError(Exception):
    """Base exception for all MindSwarm errors."""
    
    def __init__(
        self,
        message: str,
        error_code: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.details = details or {}

    def __str__(self) -> str:
        if self.error_code:
            return f"[{self.error_code}] {self.message}"
        return self.message


class ComponentError(MindSwarmError):
    """Exception raised when component operations fail."""
    
    def __init__(
        self,
        component_id: str,
        operation: str,
        message: str,
        error_code: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message, error_code, details)
        self.component_id = component_id
        self.operation = operation

    def __str__(self) -> str:
        prefix = f"Component '{self.component_id}' {self.operation} failed"
        if self.error_code:
            return f"[{self.error_code}] {prefix}: {self.message}"
        return f"{prefix}: {self.message}"


class ValidationError(MindSwarmError):
    """Exception raised when validation fails."""
    
    def __init__(
        self,
        field: str,
        value: Any,
        message: str,
        error_code: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message, error_code, details)
        self.field = field
        self.value = value

    def __str__(self) -> str:
        prefix = f"Validation failed for field '{self.field}'"
        if self.error_code:
            return f"[{self.error_code}] {prefix}: {self.message}"
        return f"{prefix}: {self.message}"


class RuntimeError(MindSwarmError):
    """Exception raised when runtime operations fail."""
    pass


class ConfigurationError(MindSwarmError):
    """Exception raised when configuration is invalid."""
    pass


class AuthenticationError(MindSwarmError):
    """Exception raised when authentication fails."""
    pass


class AuthorizationError(MindSwarmError):
    """Exception raised when authorization fails."""
    pass


class CommunicationError(MindSwarmError):
    """Exception raised when communication (mail/messaging) fails."""
    pass


class StorageError(MindSwarmError):
    """Exception raised when storage operations fail."""
    pass