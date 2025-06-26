"""
Core logging infrastructure for MindSwarm engine.
"""

import logging
import sys
from typing import Any, Dict, Optional

import structlog


def setup_logging(
    level: str = "INFO",
    structured: bool = True,
    add_timestamp: bool = True,
    add_caller: bool = False,
) -> None:
    """
    Set up structured logging for MindSwarm Core.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        structured: Whether to use structured logging
        add_timestamp: Whether to add timestamps to logs
        add_caller: Whether to add caller information to logs
    """
    # Configure standard library logging
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(message)s",
        stream=sys.stdout,
    )
    
    # Configure processors for structured logging
    processors = []
    
    if add_timestamp:
        processors.append(structlog.processors.TimeStamper(fmt="iso"))
    
    if add_caller:
        processors.append(structlog.processors.add_log_level)
        processors.append(structlog.processors.StackInfoRenderer())
    
    processors.extend([
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.CallsiteParameterAdder(
            parameters=[structlog.processors.CallsiteParameter.FILENAME,
                       structlog.processors.CallsiteParameter.LINENO]
        ),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
    ])
    
    if structured:
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer(colors=True))
    
    # Configure structlog
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str, **context: Any) -> structlog.BoundLogger:
    """
    Get a logger instance with optional context.
    
    Args:
        name: Logger name (typically __name__)
        **context: Additional context to bind to the logger
        
    Returns:
        Configured logger instance
    """
    logger = structlog.get_logger(name)
    
    if context:
        logger = logger.bind(**context)
    
    return logger


def get_component_logger(
    component_type: str,
    component_id: str,
    **context: Any
) -> structlog.BoundLogger:
    """
    Get a logger for a specific component with component context.
    
    Args:
        component_type: Type of component (agent, tool, service, etc.)
        component_id: Unique identifier for the component
        **context: Additional context to bind to the logger
        
    Returns:
        Component logger with bound context
    """
    logger_name = f"mindswarm.{component_type}"
    logger = get_logger(logger_name)
    
    component_context = {
        "component_type": component_type,
        "component_id": component_id,
        **context
    }
    
    return logger.bind(**component_context)


def log_operation(
    logger: structlog.BoundLogger,
    operation: str,
    success: bool,
    duration_ms: Optional[float] = None,
    **details: Any
) -> None:
    """
    Log an operation result with standardized format.
    
    Args:
        logger: Logger instance to use
        operation: Name of the operation
        success: Whether the operation succeeded
        duration_ms: Operation duration in milliseconds
        **details: Additional operation details
    """
    context = {
        "operation": operation,
        "success": success,
        **details
    }
    
    if duration_ms is not None:
        context["duration_ms"] = duration_ms
    
    if success:
        logger.info("Operation completed successfully", **context)
    else:
        logger.error("Operation failed", **context)