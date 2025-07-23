"""
Type definitions for the M-brain system.

This module contains all the concrete type definitions used throughout
the M-brain implementation, replacing generic Any types with specific
structured types.
"""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal, Protocol, TypedDict

if TYPE_CHECKING:
    from mind_swarm.agent.mbrain.brain_channel import BrainChannel
    from mind_swarm.agent.mbrain.mbrain_narrative_logger import MBrainNarrativeLogger
    from mind_swarm.agent.mbrain.mbrain_state import MBrainState

# =============================================================================
# Agent Context Types
# =============================================================================


class AgentContext(TypedDict):
    """Context passed to M-brain modules during execution."""

    brain_name: str
    mbrain_state: "MBrainState"  # Forward reference
    tools: dict[str, "ToolDefinition"]
    available_tools: dict[
        str, "ToolDefinition"
    ]  # Same as tools, kept for compatibility
    tool_executor: "ToolExecutor"  # Forward reference
    mail_content: str
    brain_channel: "BrainChannel"  # Not optional based on user feedback
    narrative_logger: "MBrainNarrativeLogger"  # Not optional based on user feedback
    all_brain_tools: dict[str, dict[str, "ToolDefinition"]]
    static_memory: "StaticMemory"


# =============================================================================
# Tool Types
# =============================================================================


class ToolParameterSchema(TypedDict):
    """JSON Schema for tool parameters."""

    type: str
    properties: dict[str, dict[str, str]]
    required: list[str]
    additionalProperties: bool


class ToolDefinition(TypedDict):
    """Complete definition of a tool."""

    name: str
    description: str
    parameters_schema: ToolParameterSchema
    execute_async: Callable[..., Awaitable[dict[str, object]]]
    knowledge_pack: str | None


class ToolResult(TypedDict):
    """Result from tool execution."""

    success: bool
    result: object  # Tool-specific result data
    error: str | None
    duration_ms: float | None


class ToolExecution(TypedDict):
    """Record of a tool execution."""

    tool_name: str
    arguments: dict[str, object]
    result: ToolResult
    timestamp: datetime
    brain_name: str


# =============================================================================
# Memory and Knowledge Types
# =============================================================================


class KnowledgeItem(TypedDict):
    """A piece of knowledge with metadata."""

    source: str
    content: str
    relevance_score: float
    metadata: dict[str, str]
    timestamp: datetime


class SearchRecord(TypedDict):
    """Record of a search operation."""

    query: str
    search_type: Literal["semantic", "keyword", "hybrid"]
    results_count: int
    results: list[KnowledgeItem]
    timestamp: datetime
    duration_ms: float


class ErrorRecord(TypedDict):
    """Record of an error."""

    error_type: str
    message: str
    context: dict[str, str]
    stack_trace: str | None
    timestamp: datetime
    brain_name: str | None


# Static memory can contain various primitive types
StaticMemoryValue = str | int | float | bool | list[str] | dict[str, str]


class SharedStaticMemory(TypedDict, total=False):
    """Shared static memory for all brains in an agent."""

    # Agent identity
    agent_id: str
    subspace_name: str
    agent_email: str
    mbrain_type: str

    # Agent-level configuration
    role: str
    description: str

    # Shared knowledge
    shared_knowledge: str  # Expanded shared knowledge packs (legacy)
    shared_knowledge_packs: list[dict[str, str]]  # New structured format

    # Tool capabilities across all brains
    brain_tools: list[dict[str, Any]]  # Structured tools list for all brains

    # Brain configuration
    starting_brain: str  # The brain to start in
    available_brains: list[dict[str, Any]]  # List of available brains with roles

    # Any other agent-level static data
    metadata: dict[str, Any]

    # Dynamic brain-specific entries (brain_name_rom, brain_name_knowledge_packs, etc.)
    # These are added dynamically during runtime so we need Any to handle them


class BrainStaticMemory(TypedDict, total=False):
    """Brain-specific static memory."""

    # Brain identity
    brain_role: str
    brain_type: str

    # Brain-specific configuration
    capabilities: list[str]
    focus_area: str

    # Brain-specific knowledge
    knowledge_packs: list[str]
    expanded_knowledge: str

    # Brain-specific facts/config
    brain_config: dict[str, Any]


# Keep the old name as an alias for backward compatibility temporarily
StaticMemory = BrainStaticMemory

# ROM (Read-Only Memory) aliases
SharedROM = SharedStaticMemory
BrainROM = BrainStaticMemory


# =============================================================================
# Mail and Communication Types
# =============================================================================


class MailMetadata(TypedDict, total=False):
    """Optional metadata for mail messages."""

    priority: Literal["low", "normal", "high", "urgent"]
    tags: list[str]
    thread_id: str
    attachments: list[str]
    custom_headers: dict[str, str]
    reply_to: str
    importance: float


class MailContent(TypedDict):
    """Core mail message content."""

    from_address: str
    to_address: str
    subject: str
    body: str
    timestamp: str
    message_id: str
    metadata: MailMetadata | None


class MailBatch(TypedDict):
    """Batch of mail messages."""

    messages: list[MailContent]
    batch_id: str
    total_count: int


# =============================================================================
# Brain Communication Types
# =============================================================================


class QueryContent(TypedDict):
    """Content for brain queries."""

    query_type: Literal["search", "analyze", "decide", "plan"]
    query_data: dict[str, object]
    context: dict[str, str]
    timeout_ms: int | None


class ResponseContent(TypedDict):
    """Content for brain responses."""

    status: Literal["success", "error", "partial"]
    data: dict[str, object]
    error: str | None
    processing_time_ms: float


class NotificationContent(TypedDict):
    """Content for brain notifications."""

    notification_type: Literal["state_change", "progress", "warning", "info"]
    message: str
    data: dict[str, object]
    timestamp: datetime


# Union type for all brain message contents
BrainMessageContent = QueryContent | ResponseContent | NotificationContent


class BrainMessage(TypedDict):
    """Complete brain message."""

    message_type: Literal["query", "response", "notification"]
    content: BrainMessageContent
    source_brain: str
    target_brain: str | None
    correlation_id: str


# =============================================================================
# Brain Configuration Types
# =============================================================================


class BrainToolSet(TypedDict):
    """Tool configuration for a brain."""

    tool_sets: list[str]  # Directory names like ["communication", "filesystem"]
    excluded_tools: list[str] | None  # Specific tools to exclude


class BrainConfig(TypedDict):
    """Configuration for a single brain."""

    brain_id: str
    modules: list[str]  # Module paths like "mbrain_modules.doer_brain.DoerBrainModule"
    tools: BrainToolSet
    static_memory: StaticMemory
    max_transitions: int
    temperature: float | None
    max_tokens: int | None


class MBrainMetadata(TypedDict, total=False):
    """Metadata for M-brain configuration."""

    description: str
    version: str
    author: str
    logs_to: str
    enable_hierarchical_memory: bool


class MBrainConfigDict(TypedDict):
    """Complete M-brain configuration."""

    mbrain_id: str
    initial_brain: str
    brains: dict[str, BrainConfig]
    transitions: dict[str, list[str]]
    metadata: MBrainMetadata
    provider: str
    model_id: str
    api_key: str | None


# =============================================================================
# Execution State Types
# =============================================================================


class TransitionRecord(TypedDict):
    """Record of a brain transition."""

    from_brain: str
    to_brain: str
    reason: str
    timestamp: datetime
    transition_number: int


class BrainMemoryEntry(TypedDict):
    """Memory entry for a specific brain."""

    last_updated: datetime
    entries: dict[str, StaticMemoryValue]


class ExecutionMetrics(TypedDict):
    """Metrics for M-brain execution."""

    total_transitions: int
    total_tool_executions: int
    total_errors: int
    total_tokens_used: int
    execution_time_ms: float
    brain_times_ms: dict[str, float]


# =============================================================================
# Protocol Definitions
# =============================================================================


class NarrativeLogger(Protocol):
    """Protocol for narrative logging functionality."""

    def log_agent_awakening(self, reason: str) -> None:
        """Log when the agent wakes up."""
        ...

    def log_agent_monologue(self, thought: str) -> None:
        """Log what the agent is thinking."""
        ...

    def log_info(self, info: str) -> None:
        """Log informational messages."""
        ...

    def log_brain_activation(
        self, brain_name: str, transition: int, max_transitions: int
    ) -> None:
        """Log when a brain is activated."""
        ...

    def log_brain_thinking(self, brain_name: str, thought: str) -> None:
        """Log what a specific brain is thinking."""
        ...

    def log_brain_transition(self, from_brain: str, to_brain: str) -> None:
        """Log brain transitions."""
        ...

    def log_tool_use(
        self, brain_name: str, tool_name: str, args: dict[str, object], result: object
    ) -> None:
        """Log tool execution by a brain."""
        ...

    def log_mail_received(self, mail_count: int, summary: str) -> None:
        """Log when mail is received."""
        ...

    def log_completion(self, status: str, transitions: int) -> None:
        """Log when processing is complete."""
        ...

    def log_llm_call(
        self,
        prompt: str,
        response: str,
        model: str | None = None,
        tokens_used: dict[str, int] | None = None,
    ) -> None:
        """Log an LLM call with prompt and response."""
        ...

    def close(self) -> None:
        """Close the logger."""
        ...


class ToolExecutor(Protocol):
    """Protocol for tool execution functionality."""

    async def execute_tool(
        self, tool_name: str, arguments: dict[str, object]
    ) -> ToolResult:
        """Execute a tool with given arguments."""
        ...

    def get_available_tools(self) -> dict[str, ToolDefinition]:
        """Get all available tools."""
        ...


# =============================================================================
# DSPy Module Types
# =============================================================================


class DSPyModuleResult(TypedDict):
    """Result from a DSPy module execution."""

    next_brain: str | None
    response: str | None
    reasoning: str | None
    confidence: float | None
    metadata: dict[str, object]


# =============================================================================
# Behavioral Test Types
# =============================================================================


class BehavioralTestContext(TypedDict):
    """Context for behavioral test execution."""

    test_id: str
    test_name: str
    started_at: str  # ISO format datetime
    execution_trace: list[str]
