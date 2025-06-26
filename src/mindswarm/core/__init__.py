"""
MindSwarm Core Infrastructure

This module provides the foundational infrastructure for the MindSwarm execution engine,
including communication protocols, logging systems, and core utilities.
"""

# Exception types
from .exceptions import (
    MindSwarmError,
    ConfigurationError,
    ValidationError,
    ComponentError,
    CommunicationError,
    StorageError,
    AuthenticationError,
    AuthorizationError,
)

# Logging infrastructure
from .logging import (
    # Basic logging
    setup_logging,
    get_logger,
    get_component_logger,
    log_operation,
    configure_logging,
    # Structured logging
    ComponentType,
    LogLevel,
    LogSource,
    LogMessage,
    EnhancedLogMessage,
    OperationLogger,
    log_event,
    # Narrative logging
    AgentNarrativeLogger,
    get_narrative_logger,
)

__all__ = [
    # Exceptions
    "MindSwarmError",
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
    "get_narrative_logger",
]