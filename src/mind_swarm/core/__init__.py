"""
Mind-Swarm Core Infrastructure

This module provides the foundational infrastructure for the Mind-Swarm execution engine,
including communication protocols, logging systems, and core utilities.
"""

# Exception types
from .exceptions import (
    AuthenticationError,
    AuthorizationError,
    CommunicationError,
    ComponentError,
    ConfigurationError,
    Mind_SwarmError,
    StorageError,
    ValidationError,
)

# Logging infrastructure
from .logging import (  # Basic logging; Structured logging; Narrative logging
    AgentNarrativeLogger,
    ComponentType,
    EnhancedLogMessage,
    LogLevel,
    LogMessage,
    LogSource,
    OperationLogger,
    configure_logging,
    get_component_logger,
    get_logger,
    log_event,
    log_operation,
    setup_logging,
)

__all__ = [
    # Exceptions
    "Mind_SwarmError",
    "ConfigurationError",
    "ValidationError",
    "ComponentError",
    "CommunicationError",
    "StorageError",
    "AuthenticationError",
    "AuthorizationError",
    # Basic logging
    "setup_logging",
    "get_logger",
    "get_component_logger",
    "log_operation",
    "configure_logging",
    # Structured logging
    "ComponentType",
    "LogLevel",
    "LogSource",
    "LogMessage",
    "EnhancedLogMessage",
    "OperationLogger",
    "log_event",
    # Narrative logging
    "AgentNarrativeLogger",
]
