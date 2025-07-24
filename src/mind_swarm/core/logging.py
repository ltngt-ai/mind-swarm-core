"""
Comprehensive logging infrastructure for Mind-Swarm Core.

This module provides:
- Structured logging with contextual information
- Multi-file logging with component separation
- Operation tracking with timing
- Enhanced debugging support
"""

import json
import logging
import logging.config
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Literal, TextIO

import structlog
from structlog.types import Processor


class LogLevel(Enum):
    """Standard log levels with descriptions."""

    DEBUG = "DEBUG"  # Detailed information for diagnosing problems
    INFO = "INFO"  # Confirmation that things are working as expected
    WARNING = "WARNING"  # Something unexpected happened or potential problem
    ERROR = "ERROR"  # Serious problem, function failed
    CRITICAL = "CRITICAL"  # Program may be unable to continue


class ComponentType(Enum):
    """Types of components that generate logs."""

    AGENT = "agent"  # Agent operations
    TOOL = "tool"  # Tool executions
    SERVICE = "service"  # Service operations
    SERVER = "server"  # Server operations
    WEBSOCKET = "websocket"  # WebSocket communications
    MAIL = "mail"  # Mail system operations
    STORAGE = "storage"  # Storage operations
    AUTH = "auth"  # Authentication operations
    RUNTIME = "runtime"  # Runtime loading operations


class LogSource(Enum):
    """Identifies the source of log messages for multi-source debugging."""

    ENGINE = "engine"  # Core engine operations
    RUNTIME = "runtime"  # Runtime data operations
    AGENT = "agent"  # Agent-generated logs
    TOOL = "tool"  # Tool-generated logs
    SERVICE = "service"  # Service-generated logs
    USER = "user"  # User-initiated operations
    SYSTEM = "system"  # System-level operations
    TEST = "test"  # Test execution logs


@dataclass
class LogMessage:
    """Structured log message with rich context."""

    level: LogLevel
    component: ComponentType
    action: str  # Verb describing the event
    event_summary: str  # Human-readable summary
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    event_id: str | None = None  # Unique ID for this event
    duration_ms: float | None = None  # Duration in milliseconds
    details: dict[str, Any] = field(default_factory=dict)  # Additional context

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for logging."""
        data = {
            "timestamp": self.timestamp,
            "level": self.level.value,
            "component": self.component.value,
            "action": self.action,
            "event_summary": self.event_summary,
            "event_id": self.event_id,
            "duration_ms": self.duration_ms,
            "details": self.details,
        }
        return {k: v for k, v in data.items() if v is not None}


@dataclass
class EnhancedLogMessage(LogMessage):
    """Extended log message with debugging and correlation context."""

    source: LogSource | None = None
    correlation_id: str | None = None  # Links related events
    parent_id: str | None = None  # For nested operations
    agent_id: str | None = None
    project_id: str | None = None
    tags: list[str] = field(default_factory=list)
    performance_metrics: dict[str, float] | None = None
    stack_trace: str | None = None
    context_snapshot: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary including enhanced fields."""
        data = super().to_dict()

        enhanced_fields = {
            "source": self.source.value if self.source else None,
            "correlation_id": self.correlation_id,
            "parent_id": self.parent_id,
            "agent_id": self.agent_id,
            "project_id": self.project_id,
            "tags": self.tags if self.tags else None,
            "performance_metrics": self.performance_metrics,
            "stack_trace": self.stack_trace,
            "context_snapshot": self.context_snapshot,
        }

        data.update({k: v for k, v in enhanced_fields.items() if v is not None})
        return data


def setup_logging(
    level: str = "INFO",
    structured: bool = True,
    add_timestamp: bool = True,
    add_caller: bool = False,
    console: bool = True,
    log_dir: str | None = None,
    port: int | None = None,
    enable_file_logging: bool = False,
) -> dict[str, str]:
    """
    Set up logging for Mind-Swarm Core.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        structured: Whether to use structured JSON logging
        add_timestamp: Whether to add timestamps to logs
        add_caller: Whether to add caller information to logs
        console: Whether to output to console
        log_dir: Directory for log files (if enable_file_logging=True)
        port: Optional port for server isolation
        enable_file_logging: Whether to enable file logging

    Returns:
        Dictionary mapping component names to log file paths (empty if file logging disabled)
    """
    # Remove existing handlers
    for handler in logging.root.handlers[:]:
        logging.root.removeHandler(handler)

    # Configure processors for structured logging
    processors: list[Processor] = []

    if add_timestamp:
        processors.append(structlog.processors.TimeStamper(fmt="iso"))

    processors.extend(
        [
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
        ]
    )

    if add_caller:
        processors.append(
            structlog.processors.CallsiteParameterAdder(
                parameters=[
                    structlog.processors.CallsiteParameter.FILENAME,
                    structlog.processors.CallsiteParameter.LINENO,
                ]
            )
        )

    processors.extend(
        [
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
        ]
    )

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

    # Configure standard library logging
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper()))

    # Console handler
    if console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(getattr(logging, level.upper()))
        if structured:
            # For structured output, just use the message
            console_handler.setFormatter(logging.Formatter("%(message)s"))
        else:
            # For console output, use a readable format
            console_handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
                )
            )
        root_logger.addHandler(console_handler)

    # File logging
    log_paths = {}
    if enable_file_logging:
        log_paths = _setup_file_logging(log_dir or "logs", port, level)

    # Suppress noisy third-party loggers
    for logger_name in [
        "websocket",
        "websockets",
        "websockets.client",
        "websockets.protocol",
        "websockets.server",
        "watchdog",
        "watchdog.observers",
        "watchdog.observers.inotify_buffer",
    ]:
        logging.getLogger(logger_name).setLevel(logging.WARNING)

    return log_paths


def _setup_file_logging(log_dir: str, port: int | None, level: str) -> dict[str, str]:
    """Set up file logging with component separation."""
    log_dir_path = Path(log_dir)
    log_dir_path.mkdir(exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    port_suffix = f"_port{port}" if port else ""

    log_files = {
        "server": f"mindswarm_server_{timestamp}{port_suffix}.log",
        "agent": f"mindswarm_agent_{timestamp}{port_suffix}.log",
        "tool": f"mindswarm_tool_{timestamp}{port_suffix}.log",
        "debug": f"mindswarm_debug_{timestamp}{port_suffix}.log",
    }

    log_paths = {}
    formatter = logging.Formatter(
        "%(asctime)s %(process)d %(threadName)s %(name)s - %(levelname)s - %(message)s"
    )

    root_logger = logging.getLogger()

    for component, filename in log_files.items():
        filepath = log_dir_path / filename
        handler = logging.FileHandler(filepath, mode="w")
        handler.setLevel(getattr(logging, level.upper()))
        handler.setFormatter(formatter)

        if component != "debug":
            # Component-specific handlers filter by logger name
            def make_filter(comp: str) -> Any:
                def filter_func(record: logging.LogRecord) -> bool:
                    return record.name.startswith(f"mindswarm.{comp}")

                return filter_func

            handler.addFilter(make_filter(component))

        root_logger.addHandler(handler)
        log_paths[component] = str(filepath.absolute())

    # Log setup completion
    logger = get_logger("mindswarm.server")
    logger.info("File logging configured", log_paths=log_paths)

    # Print log paths for easy access
    print("\n📁 Log files:")
    for component, path in log_paths.items():
        print(f"   {component.capitalize()}: {path}")
    print()

    return log_paths


def get_logger(name: str, **context: Any) -> Any:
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


def get_component_logger(component_type: str, component_id: str, **context: Any) -> Any:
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
        **context,
    }

    return logger.bind(**component_context)


def log_operation(
    logger: structlog.BoundLogger,
    operation: str,
    success: bool,
    duration_ms: float | None = None,
    **details: Any,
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
    context = {"operation": operation, "success": success, **details}

    if duration_ms is not None:
        context["duration_ms"] = duration_ms

    if success:
        logger.info("Operation completed", **context)
    else:
        logger.error("Operation failed", **context)


def log_event(log_message: LogMessage, logger_name: str = "mindswarm") -> None:
    """Log a structured event.

    Args:
        log_message: The structured log message
        logger_name: Logger name to use
    """
    logger = get_logger(logger_name)
    extra_data = log_message.to_dict()

    level_map = {
        LogLevel.DEBUG: logging.DEBUG,
        LogLevel.INFO: logging.INFO,
        LogLevel.WARNING: logging.WARNING,
        LogLevel.ERROR: logging.ERROR,
        LogLevel.CRITICAL: logging.CRITICAL,
    }

    level_int = level_map.get(log_message.level, logging.INFO)
    # Structlog's log method signature is different - use specific level methods
    if level_int == logging.DEBUG:
        logger.debug(log_message.event_summary, **extra_data)
    elif level_int == logging.INFO:
        logger.info(log_message.event_summary, **extra_data)
    elif level_int == logging.WARNING:
        logger.warning(log_message.event_summary, **extra_data)
    elif level_int == logging.ERROR:
        logger.error(log_message.event_summary, **extra_data)
    elif level_int == logging.CRITICAL:
        logger.critical(log_message.event_summary, **extra_data)


class OperationLogger:
    """Context manager for logging operations with timing."""

    def __init__(
        self,
        logger: structlog.BoundLogger,
        operation: str,
        component_type: ComponentType | None = None,
        **context: Any,
    ):
        self.logger = logger
        self.operation = operation
        self.component_type = component_type
        self.context = context
        self.start_time: datetime | None = None
        self.success = False

    def __enter__(self) -> "OperationLogger":
        self.start_time = datetime.now(timezone.utc)
        log_context = {"operation": self.operation, **self.context}
        if self.component_type:
            log_context["component"] = self.component_type.value

        self.logger.debug(f"Starting {self.operation}", **log_context)
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> Literal[False]:
        duration_ms = None
        if self.start_time:
            duration = datetime.now(timezone.utc) - self.start_time
            duration_ms = duration.total_seconds() * 1000

        log_context = {
            "operation": self.operation,
            "duration_ms": duration_ms,
            **self.context,
        }
        if self.component_type:
            log_context["component"] = self.component_type.value

        if exc_type is None:
            self.success = True
            log_context["success"] = True
            self.logger.info(f"Completed {self.operation}", **log_context)
        else:
            log_context["success"] = False
            log_context["error"] = str(exc_val)
            self.logger.error(f"Failed {self.operation}", exc_info=True, **log_context)

        return False  # Don't suppress exceptions


# For backward compatibility and simpler imports
def configure_logging(level: str = "INFO") -> None:
    """Configure structured logging (backward compatibility wrapper)."""
    setup_logging(level=level, structured=True)


# ===== AGENT NARRATIVE LOGGING =====
# This is the most important logging feature - it creates human-readable
# narrative logs that show what agents are thinking and doing


class AgentNarrativeLogger:
    """Provides agent-centric narrative logging.

    This creates human-readable log files that track what agents are
    thinking and doing, making it easy to understand agent behavior.
    """

    def __init__(self, agent: Any = None, log_dir: str | None = None):
        """
        Initialize the narrative logger.

        Args:
            agent: The agent instance this logger belongs to (provides access to project_id, email, etc.)
            log_dir: Directory for agent logs. Defaults to logs/agents/
        """
        self.agent = agent
        if log_dir is None:
            # Use PathManager for consistent log directory resolution
            try:
                from mind_swarm.services.path_manager import get_path_manager

                path_manager = get_path_manager()

                server_port = int(os.environ.get("MIND_SWARM_PORT", "8000"))
                if server_port != 8000:
                    log_dir = str(path_manager.get_agent_logs_by_port_path(server_port))
                else:
                    log_dir = str(path_manager.get_system_logs_path() / "agents")
            except Exception:
                # Fallback if PathManager not available
                server_port_str = os.environ.get("MIND_SWARM_PORT", "8000")
                if server_port_str != "8000":
                    log_dir = os.path.join(
                        os.getcwd(), "logs", f"agents_port{server_port_str}"
                    )
                else:
                    log_dir = os.path.join(os.getcwd(), "logs", "agents")

        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

        # Store file handles for each agent
        self.agent_files: dict[str, TextIO] = {}

        # Session timestamp for this run
        self.session_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # Track last timestamp shown for each agent
        self.last_timestamp: dict[str, datetime] = {}

        # Track agent status information
        self.agent_status: dict[str, dict[str, Any]] = {}

    def _get_agent_file(self, agent_id: str, agent_name: str | None = None) -> TextIO:
        """Get or create the file handle for an agent."""
        if agent_id in self.agent_files:
            return self.agent_files[agent_id]

        # Extract project_id from agent if available
        project_id = None
        if self.agent:
            # Try different ways to get project_id
            if hasattr(self.agent, "context") and hasattr(
                self.agent.context, "project_id"
            ):
                project_id = self.agent.context.project_id
                # Debug logging
                import logging

                logging.getLogger(__name__).debug(
                    f"AgentNarrativeLogger: Found project_id '{project_id}' from agent.context for {agent_id}"
                )
            elif hasattr(self.agent, "project_id"):
                project_id = self.agent.project_id

        # Create log file name
        filename = f"agent_{agent_id}_{self.session_timestamp}.narrative.log"

        # Use project-specific subdirectory if we have a project_id
        if project_id and project_id != "None":  # Check for string "None" too
            filepath = self.log_dir / str(project_id) / filename
            # Ensure project directory exists
            (self.log_dir / str(project_id)).mkdir(parents=True, exist_ok=True)
        else:
            # No project_id available - use flat structure
            filepath = self.log_dir / filename

        # Open file for writing
        file_handle = open(filepath, "w", encoding="utf-8")
        self.agent_files[agent_id] = file_handle

        # Write header
        file_handle.write("=== Agent Narrative Log ===\n")
        file_handle.write(f"Agent: {agent_name or agent_id}\n")
        file_handle.write(f"Session: {self.session_timestamp}\n")
        file_handle.write(f"{'=' * 40}\n\n")
        file_handle.flush()

        return file_handle

    def _should_show_timestamp(self, agent_id: str) -> bool:
        """Determine if we should show a timestamp (once per minute max)."""
        now = datetime.now()

        if agent_id not in self.last_timestamp:
            self.last_timestamp[agent_id] = now
            return True

        # Show timestamp if more than a minute has passed
        if now - self.last_timestamp[agent_id] > timedelta(minutes=1):
            self.last_timestamp[agent_id] = now
            return True

        return False

    def _write_line(
        self, agent_id: str, content: str, agent_name: str | None = None
    ) -> None:
        """Write a line to the agent's log."""
        file_handle = self._get_agent_file(agent_id, agent_name)

        # Add timestamp if needed
        if self._should_show_timestamp(agent_id):
            timestamp = datetime.now().strftime("%H:%M")
            file_handle.write(f"\n[{timestamp}]\n")

        file_handle.write(f"{content}\n")
        file_handle.flush()

    def log_agent_monologue(
        self, agent_id: str, monologue: str, agent_name: str | None = None
    ) -> None:
        """Log the agent's internal monologue (what it's thinking)."""
        self._write_line(agent_id, f"💭 {monologue}", agent_name)

    def log_agent_awakening(self, agent_id: str, agent_name: str, reason: str) -> None:
        """Log when an agent wakes up."""
        self._write_line(agent_id, f"💡 I'm awake! {reason}", agent_name)

    def log_mail_received(
        self,
        agent_id: str,
        from_entity: str,
        subject: str,
        content: str,
        agent_name: str | None = None,
    ) -> None:
        """Log when an agent receives mail."""
        self._write_line(agent_id, f"\n📬 Received mail from {from_entity}", agent_name)
        if subject:
            self._write_line(agent_id, f"   Subject: {subject}", agent_name)

        # Pretty format content if it contains JSON
        if content.strip().startswith("{") and content.strip().endswith("}"):
            try:
                import json

                content_dict = json.loads(content)
                content_json = json.dumps(content_dict, indent=6)
                for line in content_json.split("\n"):
                    self._write_line(agent_id, f"   {line}", agent_name)
            except (json.JSONDecodeError, ValueError):
                # Not valid JSON, log as-is with quotes
                for line in content.split("\n"):
                    self._write_line(agent_id, f'   "{line}"', agent_name)
        else:
            # Regular content with quotes
            for line in content.split("\n"):
                self._write_line(agent_id, f'   "{line}"', agent_name)

    def log_agent_thinking(
        self, agent_id: str, thought: str, agent_name: str | None = None
    ) -> None:
        """Log what the agent is thinking."""
        self._write_line(agent_id, f"\n🤔 {thought}", agent_name)

    def log_tool_use(
        self,
        agent_id: str,
        tool_name: str,
        purpose: str,
        args: dict[str, Any],
        agent_name: str | None = None,
    ) -> None:
        """Log when an agent uses a tool."""
        # Format tool use in a narrative way
        tool_descriptions = {
            "write_file": "Creating file",
            "read_file": "Reading",
            "execute_command": "Running command",
            "send_mail": "Sending mail to",
            "reply_mail": "Replying to mail for",
            "list_files": "Listing files in",
            "edit_file": "Editing",
            "delete_file": "Deleting",
        }

        description = tool_descriptions.get(tool_name, f"Using {tool_name}")

        # Add purpose if provided
        if purpose:
            description = f"{purpose} - {description}"

        # Extract key information from args for narrative
        if tool_name == "send_mail" or tool_name == "reply_mail":
            to = args.get("to", args.get("to_address", ""))
            subject = args.get("subject", "")
            body = args.get("body", args.get("content", ""))

            self._write_line(agent_id, f"\n🛠️ {description} '{to}'", agent_name)
            if subject:
                self._write_line(agent_id, f"   Subject: {subject}", agent_name)
            if body:
                # Truncate body if too long, but show some content
                body_preview = body[:200] + "..." if len(body) > 200 else body
                self._write_line(agent_id, f"   Body: {body_preview}", agent_name)
        elif tool_name in ["write_file", "read_file", "edit_file"]:
            path = args.get("path", "unknown")
            self._write_line(agent_id, f"\n🛠️ {description} '{path}'", agent_name)
        else:
            self._write_line(agent_id, f"\n🛠️ {description}", agent_name)

        # Always log all parameters (except for already displayed ones)
        if args:
            # For already displayed tools, exclude the shown params
            excluded_params = set()
            if tool_name in ["send_mail", "reply_mail"]:
                excluded_params = {"to", "to_address", "subject", "body", "content"}
            elif tool_name in ["write_file", "read_file", "edit_file"]:
                excluded_params = {"path"}

            # Log remaining parameters
            remaining_params = {
                k: v for k, v in args.items() if k not in excluded_params
            }
            if remaining_params:
                try:
                    params_str = json.dumps(remaining_params, indent=6)
                    if len(params_str) < 100 and "\n" not in params_str:
                        self._write_line(
                            agent_id, f"   Parameters: {params_str}", agent_name
                        )
                    else:
                        self._write_line(agent_id, "   Parameters:", agent_name)
                        for line in params_str.split("\n"):
                            self._write_line(agent_id, f"     {line}", agent_name)
                except (TypeError, ValueError):
                    # Fallback for non-JSON serializable params
                    self._write_line(
                        agent_id,
                        f"   Parameters: {str(remaining_params)[:200]}",
                        agent_name,
                    )

    def log_tool_result(
        self,
        agent_id: str,
        tool_name: str,
        success: bool,
        result: Any,
        agent_name: str | None = None,
    ) -> None:
        """Log the result of a tool use."""
        if success:
            # Try to pretty print if it's a dict or JSON-like result
            if isinstance(result, dict):
                try:
                    import json

                    result_json = json.dumps(result, indent=6)
                    # If it's short enough, show inline
                    if len(result_json) < 150 and "\n" not in result_json:
                        self._write_line(
                            agent_id, f"   ✓ Result: {result_json}", agent_name
                        )
                    else:
                        # Show as pretty printed JSON
                        self._write_line(agent_id, "   ✓ Result:", agent_name)
                        for line in result_json.split("\n"):
                            self._write_line(agent_id, f"     {line}", agent_name)
                except (json.JSONDecodeError, TypeError, ValueError):
                    # Fall back to truncated string
                    result_str = (
                        str(result)[:200] + "..."
                        if len(str(result)) > 200
                        else str(result)
                    )
                    self._write_line(agent_id, f"   ✓ Result: {result_str}", agent_name)
            else:
                result_str = (
                    str(result)[:200] + "..." if len(str(result)) > 200 else str(result)
                )
                self._write_line(agent_id, f"   ✓ Result: {result_str}", agent_name)
        else:
            error_msg = str(result) if result else "Unknown error"
            self._write_line(agent_id, f"   ✗ Failed: {error_msg}", agent_name)

    def log_agent_sleeping(
        self, agent_id: str, reason: str, agent_name: str | None = None
    ) -> None:
        """Log when an agent goes to sleep."""
        self._write_line(agent_id, f"\n😴 Going to sleep. {reason}", agent_name)

    def log_agent_state_change(
        self,
        agent_id: str,
        old_state: str,
        new_state: str,
        reason: str,
        agent_name: str | None = None,
    ) -> None:
        """Log when an agent changes state."""
        state_icons = {"IDLE": "💤", "ACTIVE": "⚡", "STOPPED": "🛑"}
        old_icon = state_icons.get(old_state, "❓")
        new_icon = state_icons.get(new_state, "❓")
        self._write_line(
            agent_id,
            f"\n{old_icon} → {new_icon} State: {old_state} → {new_state} ({reason})",
            agent_name,
        )

    def log_error(
        self, agent_id: str, error: str, agent_name: str | None = None
    ) -> None:
        """Log an error."""
        self._write_line(agent_id, f"\n❌ Error: {error}", agent_name)

    def log_system_prompt(
        self, agent_id: str, system_prompt: str, agent_name: str | None = None
    ) -> None:
        """Log the agent's system prompt for transparency."""
        self._write_line(agent_id, "📋 SYSTEM PROMPT:", agent_name)
        self._write_line(agent_id, f"{'─' * 50}", agent_name)
        for line in system_prompt.split("\n"):
            self._write_line(agent_id, f"{line}", agent_name)
        self._write_line(agent_id, f"{'─' * 50}", agent_name)
        self._write_line(agent_id, "", agent_name)

    def log_model_config(
        self,
        agent_id: str,
        model_name: str,
        provider: str,
        temperature: float,
        max_tokens: int | None = None,
        capabilities: str | None = None,
        context_limit: int | None = None,
        agent_name: str | None = None,
    ) -> None:
        """Log the agent's AI model configuration."""
        self._write_line(agent_id, "🤖 MODEL CONFIGURATION:", agent_name)
        self._write_line(agent_id, f"   Model: {model_name}", agent_name)
        self._write_line(agent_id, f"   Provider: {provider}", agent_name)
        self._write_line(agent_id, f"   Temperature: {temperature}", agent_name)
        if max_tokens:
            self._write_line(agent_id, f"   Max Tokens: {max_tokens}", agent_name)
        if capabilities:
            # Pretty print capabilities if it's a dict/str representation
            if isinstance(capabilities, str) and capabilities.startswith("{"):
                try:
                    import json

                    cap_dict = eval(capabilities)  # Safe since it's from our own code
                    cap_json = json.dumps(cap_dict, indent=6)
                    self._write_line(agent_id, "   Capabilities:", agent_name)
                    for line in cap_json.split("\n"):
                        self._write_line(agent_id, f"     {line}", agent_name)
                except (json.JSONDecodeError, TypeError, ValueError, SyntaxError):
                    self._write_line(
                        agent_id, f"   Capabilities: {capabilities}", agent_name
                    )
            else:
                self._write_line(
                    agent_id, f"   Capabilities: {capabilities}", agent_name
                )
        if context_limit:
            self._write_line(agent_id, f"   Context Limit: {context_limit}", agent_name)
        self._write_line(agent_id, "", agent_name)

    def log_component_reload(
        self,
        component_type: str,
        component_id: str,
        change_type: str,
        details: str | None = None,
    ) -> None:
        """
        Log a component reload event.

        Args:
            component_type: Type of component (tool, agent, template)
            component_id: ID of the component
            change_type: Type of change (modified, created, deleted)
            details: Optional additional details
        """
        # Log to all agent narratives (hot reload affects the whole system)
        timestamp = datetime.now().strftime("%H:%M")

        message = f"🔄 HOT RELOAD: {component_type} '{component_id}' {change_type}"
        if details:
            message += f" - {details}"

        # Write to all active agent logs
        active_agents = list(self.agent_files.keys())
        for agent_id in active_agents:
            self._write_line(agent_id, f"\n[{timestamp}]")
            self._write_line(agent_id, message)
            # If no details provided but we have active agents, mention that
            if not details and active_agents:
                self._write_line(agent_id, "   ℹ️ Checking for affected agents...")
            self._write_line(agent_id, "")

    def update_agent_status(
        self,
        agent_id: str,
        unread_messages: int = 0,
        custom_info: dict[str, Any] | None = None,
    ) -> None:
        """
        Update the status information for an agent.

        Args:
            agent_id: The agent's identifier
            unread_messages: Number of unread messages
            custom_info: Additional custom information
        """
        if agent_id not in self.agent_status:
            self.agent_status[agent_id] = {}

        self.agent_status[agent_id]["unread_messages"] = unread_messages
        if custom_info:
            self.agent_status[agent_id]["custom_info"] = custom_info

    def _write_status_if_needed(
        self, agent_id: str, agent_name: str | None = None
    ) -> None:
        """Write status bar if agent has status info."""
        status_info = self.agent_status.get(agent_id, {})
        if not status_info:
            return

        unread = status_info.get("unread_messages", 0)
        custom_info = status_info.get("custom_info", {})

        # Only write status if there's something to show
        if unread > 0 or custom_info:
            status_parts = []
            if unread > 0:
                status_parts.append(f"📬 {unread}")

            # Add custom info parts
            if custom_info:
                if "tokens" in custom_info:
                    status_parts.append(f"🎟️ {custom_info['tokens']}")
                if "cost" in custom_info:
                    status_parts.append(f"💰 {custom_info['cost']}")

            if status_parts:
                status_line = " | ".join(status_parts)
                self._write_line(agent_id, f"[{status_line}]", agent_name)

    def log_agent_prompt(
        self, agent_id: str, prompt: str, agent_name: str | None = None
    ) -> None:
        """Log the prompt sent to an agent."""
        self._write_status_if_needed(agent_id, agent_name)
        self._write_line(agent_id, f"📨 PROMPT: {prompt}", agent_name)

    def log_token_usage(
        self,
        agent_id: str,
        token_usage: dict[str, Any],
        context: str = "",
        agent_name: str | None = None,
    ) -> None:
        """
        Log token usage information for an agent.

        Args:
            agent_id: The agent's identifier
            token_usage: Dictionary containing token usage data
            context: Optional context for when this usage occurred
            agent_name: Optional agent name
        """
        self._write_status_if_needed(agent_id, agent_name)

        # Format token usage in a compact single line
        usage_parts = []

        if "prompt_tokens" in token_usage and token_usage["prompt_tokens"] > 0:
            usage_parts.append(f"prompt:{token_usage['prompt_tokens']}")
        if "completion_tokens" in token_usage and token_usage["completion_tokens"] > 0:
            usage_parts.append(f"completion:{token_usage['completion_tokens']}")
        if "reasoning_tokens" in token_usage and token_usage["reasoning_tokens"] > 0:
            usage_parts.append(f"reasoning:{token_usage['reasoning_tokens']}")
        if "cached_tokens" in token_usage and token_usage["cached_tokens"] > 0:
            usage_parts.append(f"cached:{token_usage['cached_tokens']}")
        if "total_tokens" in token_usage:
            usage_parts.append(f"total:{token_usage['total_tokens']}")

        if usage_parts:
            context_str = f" ({context})" if context else ""
            usage_line = f"📊 Tokens{context_str}: {' | '.join(usage_parts)}"
            self._write_line(agent_id, f"   {usage_line}", agent_name)

    def log_dependency_update(
        self,
        agent_id: str,
        dependency_type: str,
        dependency_id: str,
        status: str,
        agent_name: str | None = None,
    ) -> None:
        """Log a dependency update event for an agent.

        Args:
            agent_id: ID of the agent
            dependency_type: Type of dependency (template, knowledge_pack)
            dependency_id: ID of the dependency
            status: Status of update (received, applied, failed)
            agent_name: Optional agent name
        """
        timestamp = datetime.now().strftime("%H:%M:%S")

        if status == "received":
            self._write_line(
                agent_id, f"\n🔔 DEPENDENCY UPDATE at {timestamp}", agent_name
            )
            self._write_line(
                agent_id,
                f"   📦 {dependency_type}: '{dependency_id}' has been updated",
                agent_name,
            )
            self._write_line(agent_id, "   🔄 Refreshing system prompt...", agent_name)
        elif status == "applied":
            self._write_line(
                agent_id,
                f"   ✅ Successfully applied {dependency_type} update",
                agent_name,
            )
            self._write_line(
                agent_id,
                f"   📋 System prompt refreshed with latest '{dependency_id}'",
                agent_name,
            )
        elif status == "failed":
            self._write_line(
                agent_id, f"   ❌ Failed to apply {dependency_type} update", agent_name
            )

        self._write_line(agent_id, "", agent_name)

    def log_hot_reload(
        self, agent_id: str, system_prompt: str, agent_name: str | None = None
    ) -> None:
        """Log a hot-reloaded system prompt update."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self._write_line(
            agent_id, f"\n🔥 HOT RELOAD DETECTED at {timestamp}", agent_name
        )
        self._write_line(agent_id, f"{'═' * 60}", agent_name)
        self._write_line(agent_id, "📋 SYSTEM PROMPT UPDATED (hot-reload):", agent_name)
        self._write_line(agent_id, f"{'─' * 60}", agent_name)
        # Log the full updated system prompt
        for line in system_prompt.split("\n"):
            self._write_line(agent_id, f"{line}", agent_name)
        self._write_line(agent_id, f"{'═' * 60}", agent_name)

    def close(self) -> None:
        """Close all open file handles."""
        for file_handle in self.agent_files.values():
            if not file_handle.closed:
                file_handle.close()
        self.agent_files.clear()

    def __del__(self) -> None:
        """Ensure files are closed on deletion."""
        self.close()
