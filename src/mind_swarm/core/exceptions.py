"""
Core exception classes for MindSwarm engine.
"""

from typing import Any


class MindSwarmError(Exception):
    """Base exception for all MindSwarm errors."""

    def __init__(
        self,
        message: str,
        error_code: str | None = None,
        details: dict[str, Any] | None = None,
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
        error_code: str | None = None,
        details: dict[str, Any] | None = None,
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
        error_code: str | None = None,
        details: dict[str, Any] | None = None,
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


class ConfigError(MindSwarmError):
    """Exception raised for errors in the configuration file (loading, parsing, validation)."""

    pass


class ConfigurationError(ConfigError):
    """Alias for ConfigError for consistency."""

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


class OpenRouterAIServiceError(MindSwarmError):
    """Base class for errors during interaction with the OpenRouter API.

    Attributes:
        status_code: The HTTP status code associated with the error, if available.
        response: The requests.Response object, if available.
    """

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        response: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response = response


class OpenRouterAuthError(OpenRouterAIServiceError):
    """Raised for authentication errors (HTTP 401) with the OpenRouter API."""

    pass


class OpenRouterRateLimitError(OpenRouterAIServiceError):
    """Raised for rate limit errors (HTTP 429) with the OpenRouter API."""

    pass


class OpenRouterConnectionError(MindSwarmError):
    """Raised for network connection errors when trying to reach the OpenRouter API.

    Attributes:
        original_exception: The original exception that caused this error.
    """

    def __init__(
        self, message: str, original_exception: Exception | None = None
    ) -> None:
        super().__init__(message)
        self.original_exception = original_exception


class ClaudeMaxAIServiceError(MindSwarmError):
    """Base class for errors during interaction with the Claude Max service.

    Attributes:
        status_code: The HTTP status code associated with the error, if available.
        response: The requests.Response object, if available.
    """

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        response: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response = response


class ClaudeMaxAuthError(ClaudeMaxAIServiceError):
    """Raised for authentication errors with the Claude Max service."""

    pass


class ClaudeMaxConnectionError(MindSwarmError):
    """Raised for network connection errors when trying to reach the Claude Max service.

    Attributes:
        original_exception: The original exception that caused this error.
    """

    def __init__(
        self, message: str, original_exception: Exception | None = None
    ) -> None:
        super().__init__(message)
        self.original_exception = original_exception
