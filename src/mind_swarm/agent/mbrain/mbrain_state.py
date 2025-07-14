"""M-Brain state management with enhanced memory capabilities.

Provides unified state across all brains with specialized views,
memory curation, and intelligent context management.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from mind_swarm.agent.mbrain.constants import DEFAULT_CONTEXT_LENGTH
from mind_swarm.agent.mbrain.mbrain_memory import (
    CuratedMemory,
    HierarchicalMemoryIntegration,
    MBrainMemoryCurator,
    MemoryBudget,
    MemoryItem,
    MemoryPriority,
)
from mind_swarm.agent.mbrain.mbrain_task_list import TaskList
from mind_swarm.agent.mbrain.shared_notepad import SharedNotepad
from mind_swarm.agent.mbrain.types import (
    BrainMemoryEntry,
    ErrorRecord,
    KnowledgeItem,
    SearchRecord,
    SharedStaticMemory,
    StaticMemory,
    StaticMemoryValue,
    ToolExecution,
)
from mind_swarm.agent.memory.hierarchical_memory import HierarchicalMemory
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class KnowledgeState:
    """State related to knowledge gathering."""

    searched_packs: set[str] = field(default_factory=set)
    expanded_packs: set[str] = field(default_factory=set)
    relevant_knowledge: dict[str, KnowledgeItem] = field(default_factory=dict)
    missing_information: list[str] = field(default_factory=list)
    search_history: list[SearchRecord] = field(default_factory=list)


@dataclass
class ExecutionState:
    """State related to task execution."""

    tools_executed: list[ToolExecution] = field(default_factory=list)
    execution_results: dict[str, object] = field(default_factory=dict)
    errors: list[ErrorRecord] = field(default_factory=list)
    final_response: str | None = None


@dataclass
class BrainTransition:
    """Record of a brain transition."""

    from_brain: str
    to_brain: str
    reason: str
    timestamp: datetime = field(default_factory=datetime.now)


class SharedMemory:
    """Shared memory accessible by all brains."""

    def __init__(self) -> None:
        self._data: dict[str, StaticMemoryValue] = {}

    def set(self, key: str, value: StaticMemoryValue) -> None:
        """Set a value in shared memory."""
        self._data[key] = value

    def get(
        self, key: str, default: StaticMemoryValue | None = None
    ) -> StaticMemoryValue | None:
        """Get a value from shared memory."""
        return self._data.get(key, default)

    def update(self, data: dict[str, StaticMemoryValue]) -> None:
        """Update multiple values."""
        self._data.update(data)

    def clear(self) -> None:
        """Clear all shared memory."""
        self._data.clear()


class MBrainState:
    """Unified state for all brains in an M-Brain agent with memory curation."""

    def __init__(
        self,
        memory_curator: MBrainMemoryCurator | None = None,
        hierarchical_memory: HierarchicalMemory | None = None,
        model_name: str | None = None,
        context_length: int | None = None,
        agent_email: str | None = None,
    ) -> None:
        """Initialize M-Brain state with optional memory systems.

        Args:
            memory_curator: Optional memory curator instance
            hierarchical_memory: Optional hierarchical memory instance
            model_name: The AI model being used (for context size lookup)
            context_length: Override context length if known
            agent_email: The agent's email address for accessing mailbox
        """
        self.task_list = TaskList()
        self.knowledge = KnowledgeState()
        self.execution = ExecutionState()
        self.shared = SharedMemory()
        self.notepad = SharedNotepad()  # Freeform brain-to-brain communication

        # Shared static memory for all brains (agent identity, role, etc.)
        self.shared_static_memory: SharedStaticMemory = {}

        # Per-brain working memory
        self.brain_memory: dict[str, BrainMemoryEntry] = {}

        # Transition history
        self.transitions: list[BrainTransition] = []

        # Current brain
        self.current_brain: str | None = None

        # Tool synopses for each brain (for quick reference by other brains)
        self.brain_tool_synopses: dict[str, str] = {}

        # Agent email for accessing mailbox singleton
        self.agent_email = agent_email
        self._conversation_history_cache: tuple[
            str, int
        ] | None = None  # (cached_history, message_count)

        # Shared working memory system for all brains
        self.shared_working_memory = None

        # Determine context size from model or use override
        if context_length:
            total_context = context_length
        elif model_name:
            from mind_swarm.ai_models.model_capabilities import get_model_context_length

            total_context = get_model_context_length(model_name)
        else:
            total_context = DEFAULT_CONTEXT_LENGTH  # Default fallback

        # Store model info for logging
        self.model_name = model_name
        self.context_length = total_context

        # Memory management with model-specific context size
        self.memory_curator = memory_curator or MBrainMemoryCurator()
        self.curated_memories: dict[str, CuratedMemory] = {}
        self.memory_budget = MemoryBudget(total_context_tokens=total_context)

        # Hierarchical memory integration
        self.hierarchical_integration = HierarchicalMemoryIntegration(
            hierarchical_memory
        )

    def get_brain_view(self, brain_role: str) -> dict[str, Any]:
        """Get a focused view of state for a specific brain.

        Different brains see different aspects of the state:
        - Knowledge brain: task_list, knowledge, shared, notepad
        - Doer brain: task_list, execution, shared, relevant knowledge, notepad
        - All brains: Access to shared notepad for freeform communication
        """
        view: dict[str, Any] = {
            "task_list": self.task_list,
            "shared": self.shared,
            "notepad": self.notepad,  # All brains can access the notepad
            "current_brain": self.current_brain,
        }

        if brain_role == "knowledge":
            view["knowledge"] = self.knowledge
            view["working_memory"] = self.get_brain_memory("knowledge")
        elif brain_role == "doer":
            view["execution"] = self.execution
            view["relevant_knowledge"] = self.knowledge.relevant_knowledge
            view["working_memory"] = self.get_brain_memory("doer")
        else:
            # Future brain types get appropriate views
            view["working_memory"] = self.get_brain_memory(brain_role)

        return view

    def record_transition(self, from_brain: str, to_brain: str, reason: str) -> None:
        """Record a brain transition."""
        transition = BrainTransition(
            from_brain=from_brain, to_brain=to_brain, reason=reason
        )
        self.transitions.append(transition)
        self.current_brain = to_brain

    def get_brain_memory(self, brain_role: str) -> BrainMemoryEntry:
        """Get working memory for a specific brain."""
        if brain_role not in self.brain_memory:
            self.brain_memory[brain_role] = BrainMemoryEntry(
                last_updated=datetime.now(), entries={}
            )
        return self.brain_memory[brain_role]

    def add_tool_execution(
        self,
        tool_name: str,
        arguments: dict[str, object],
        result: object,
        success: bool = True,
        duration_ms: float | None = None,
    ) -> None:
        """Record a tool execution."""
        from .types import ToolResult

        tool_result: ToolResult = {
            "success": success,
            "result": result,
            "error": None if success else str(result),
            "duration_ms": duration_ms,
        }

        execution: ToolExecution = {
            "tool_name": tool_name,
            "arguments": arguments,
            "result": tool_result,
            "timestamp": datetime.now(),
            "brain_name": self.current_brain or "unknown",
        }
        self.execution.tools_executed.append(execution)

    def add_knowledge_search(
        self, search_type: str, query: str, results: list[KnowledgeItem]
    ) -> None:
        """Record a knowledge search."""

        search_record: SearchRecord = {
            "query": query,
            "search_type": search_type,  # type: ignore # Will be validated at runtime
            "results_count": len(results),
            "results": results,
            "timestamp": datetime.now(),
            "duration_ms": 0.0,  # Could be calculated if we track start time
        }
        self.knowledge.search_history.append(search_record)

    def mark_pack_expanded(self, pack_id: str) -> None:
        """Mark a knowledge pack as expanded."""
        self.knowledge.expanded_packs.add(pack_id)

    def is_pack_expanded(self, pack_id: str) -> bool:
        """Check if a pack has been expanded."""
        return pack_id in self.knowledge.expanded_packs

    def curate_memory_for_brain(
        self,
        brain_role: str,
        context: str,
        mail_content: dict[str, object] | None = None,
        static_memory: StaticMemory | None = None,
        include_historical: bool = True,
    ) -> CuratedMemory:
        """Curate memory specifically for a brain role."""
        static_memory = static_memory or StaticMemory()

        # Sync hierarchical memory with current state
        self.hierarchical_integration.sync_with_mbrain_state(self)

        # Initialize memory curator with hierarchical memory
        self.memory_curator.hierarchical_memory = self.hierarchical_integration.memory

        if brain_role == "knowledge":
            # Knowledge brain needs context, mail, and static knowledge
            curated = self.memory_curator.curate_for_knowledge_brain(
                context=context,
                mail_content=mail_content or {},
                static_memory=static_memory,
                mbrain_state=self,
                budget=self.memory_budget,
            )
        elif brain_role == "doer":
            # Doer brain needs actionable knowledge and execution context
            knowledge_insights = self.knowledge.relevant_knowledge
            curated = self.memory_curator.curate_for_doer_brain(
                context=context,
                knowledge_insights=knowledge_insights,
                static_memory=static_memory,
                mbrain_state=self,
                budget=self.memory_budget,
            )
        else:
            # Default curation for unknown brain types
            curated = CuratedMemory()
            curated.add_item(
                MemoryItem(
                    content=f"Context: {context}",
                    priority=MemoryPriority.CRITICAL,
                    source="context",
                    token_count=self.memory_curator.token_counter.count_tokens(context),
                )
            )

        # Add historical context if requested and space permits
        if (
            include_historical
            and curated.total_tokens
            < self.memory_budget.user_tokens * 0.9  # 90% threshold to leave space
        ):
            historical_items = self.hierarchical_integration.extract_historical_context(
                context, limit=3
            )
            for item in historical_items:
                if (
                    curated.total_tokens + item.token_count
                    < self.memory_budget.user_tokens
                ):
                    curated.add_item(item)

        # Cache the curated memory
        self.curated_memories[brain_role] = curated
        return curated

    def get_curated_memory(self, brain_role: str) -> CuratedMemory | None:
        """Get previously curated memory for a brain."""
        return self.curated_memories.get(brain_role)

    def update_memory_budget(self, budget: MemoryBudget) -> None:
        """Update the memory budget for all brains."""
        self.memory_budget = budget

    def add_memory_item(
        self,
        content: str,
        priority: MemoryPriority,
        source: str,
        brain_role: str | None = None,
    ) -> None:
        """Add a memory item to the current brain's curated memory."""
        brain = brain_role or self.current_brain
        if not brain:
            logger.warning("No brain specified for memory item")
            return

        if brain not in self.curated_memories:
            self.curated_memories[brain] = CuratedMemory()

        item = MemoryItem(
            content=content,
            priority=priority,
            source=source,
            token_count=self.memory_curator.token_counter.count_tokens(content),
        )
        self.curated_memories[brain].add_item(item)

    def get_memory_usage(self) -> dict[str, int]:
        """Get token usage across all curated memories."""
        usage = {}
        for brain_role, memory in self.curated_memories.items():
            usage[brain_role] = memory.total_tokens
        usage["total"] = sum(usage.values())
        usage["budget"] = self.memory_budget.user_tokens
        usage["remaining"] = usage["budget"] - usage["total"]
        return usage

    def log_brain_execution(
        self,
        brain_name: str,
        result: Any,
        success: bool = True,
        artifacts: list[str] | None = None,
    ) -> str:
        """Log a brain execution to hierarchical memory."""
        # Create a summary of current tasks
        task_summary = self.task_list.to_context_string()
        return self.hierarchical_integration.log_brain_execution(
            brain_name=brain_name,
            task=task_summary,
            result=result,
            success=success,
            artifacts=artifacts,
        )

    def update_feature_state(
        self,
        feature_name: str,
        status: str,
        summary: str | None = None,
        usage: str | None = None,
    ) -> None:
        """Update a feature in hierarchical memory."""
        self.hierarchical_integration.update_feature_from_execution(
            feature_name=feature_name,
            status=status,
            summary=summary,
            usage=usage,
            brain_name=self.current_brain,
        )

    def get_hierarchical_memory(self) -> HierarchicalMemory:
        """Get the hierarchical memory instance."""
        return self.hierarchical_integration.memory

    def set_shared_static_memory(self, memory: SharedStaticMemory) -> None:
        """Set the shared static memory for all brains.

        Args:
            memory: Static memory containing agent identity, role, shared knowledge
        """
        self.shared_static_memory = memory

    def get_shared_static_memory(self) -> SharedStaticMemory:
        """Get the shared static memory.

        Returns:
            The shared static memory dict
        """
        return self.shared_static_memory

    def set_brain_tools_synopsis(self, brain_name: str, tools: dict[str, Any]) -> None:
        """Generate and store a synopsis of tools for a brain.

        Args:
            brain_name: Name of the brain (e.g., "doer", "knowledge")
            tools: Dictionary of tool definitions for this brain
        """
        synopsis_lines = [f"Tools available to {brain_name} brain:"]

        for tool_name, tool_def in tools.items():
            if isinstance(tool_def, dict):
                # Extract description
                description = tool_def.get("description", "No description available")

                # Extract parameters for a quick signature
                params_schema = tool_def.get("parameters_schema", {})
                if params_schema and "properties" in params_schema:
                    required_params = params_schema.get("required", [])
                    param_parts = []

                    # Show up to 3 key parameters to keep it concise
                    for param_name, param_info in list(
                        params_schema["properties"].items()
                    )[:3]:
                        param_type = param_info.get("type", "unknown")
                        is_required = param_name in required_params
                        if is_required:
                            param_parts.append(f"{param_name}:{param_type}")
                        else:
                            param_parts.append(f"{param_name}:{param_type}?")

                    # Add ellipsis if there are more parameters
                    if len(params_schema["properties"]) > 3:
                        param_parts.append("...")

                    param_signature = (
                        f"({', '.join(param_parts)})" if param_parts else "()"
                    )
                else:
                    param_signature = "()"

                # Create one-line synopsis
                synopsis_lines.append(
                    f"  - {tool_name}{param_signature} - {description[:80]}{'...' if len(description) > 80 else ''}"
                )

        # If no tools, make it explicit
        if len(tools) == 0:
            synopsis_lines.append("  (No tools available)")

        # Store the complete synopsis
        self.brain_tool_synopses[brain_name] = "\n".join(synopsis_lines)

    def get_tools_for_brain(self, brain_name: str) -> str:
        """Get a quick synopsis of tools available to a specific brain.

        Args:
            brain_name: Name of the brain to get tools for

        Returns:
            A formatted string showing tool signatures and descriptions
        """
        return self.brain_tool_synopses.get(
            brain_name, f"No tools synopsis available for '{brain_name}' brain"
        )

    def get_all_brain_tools_synopsis(self) -> str:
        """Get a synopsis of tools for all brains.

        Returns:
            A formatted string showing all brain tool capabilities
        """
        if not self.brain_tool_synopses:
            return "No brain tool synopses available"

        return "\n\n".join(self.brain_tool_synopses.values())

    def get_conversation_history(
        self, limit: int = 10, format: str = "simple", mark_as_read: bool = False
    ) -> str:
        """Get formatted conversation history from mailbox singleton.

        Args:
            limit: Maximum number of messages to include
            format: Format style - "simple" or "detailed"
            mark_as_read: If True, atomically mark unread messages as read

        Returns:
            Formatted conversation history string for DSPy modules
        """
        if not self.agent_email:
            return "No agent email configured - cannot access conversation history"

        try:
            # Import here to avoid circular imports
            from mind_swarm.communication.mailbox import MessageStatus, get_mailbox

            mailbox = get_mailbox()

            if mark_as_read:
                # Use a dict to prevent duplicates, with message_id as key
                # Store tuple of (message, was_originally_unread)
                message_dict: dict[str, tuple[Any, bool]] = {}

                # First get unread messages and mark them as read atomically
                unread_messages = mailbox.check_mail(self.agent_email)
                for msg in unread_messages:
                    # These were unread when we got them
                    message_dict[msg.message_id] = (msg, False)

                # Then get recent messages to fill up to limit
                # This might include the same messages we just marked as read
                recent_messages = mailbox.get_recent_messages(
                    self.agent_email,
                    limit=limit,
                    include_read=True,
                    include_unread=True,
                )

                for msg in recent_messages:
                    # Only add if not already in dict (unread status takes precedence)
                    # OR if this message wasn't in the unread list
                    if msg.message_id not in message_dict:
                        # This was already read when we got it
                        message_dict[msg.message_id] = (msg, True)

                # Convert back to list, maintaining order by timestamp
                all_messages = list(message_dict.values())
                # Sort by timestamp to maintain chronological order
                all_messages.sort(key=lambda x: x[0].timestamp, reverse=True)
                # Limit to requested number
                all_messages = all_messages[:limit]
            else:
                # Get ALL recent messages (both read and unread) in one call
                # This avoids the Schrödinger's mail problem where check_mail marks them as read
                recent_messages = mailbox.get_recent_messages(
                    self.agent_email,
                    limit=limit,
                    include_read=True,
                    include_unread=True,
                )

                # Mark each message with its read status
                all_messages = []
                for msg in recent_messages:
                    is_read = msg.status == MessageStatus.READ
                    all_messages.append((msg, is_read))

            return self._format_messages_for_ai(all_messages, format)

        except Exception as e:
            logger.warning(f"Failed to get conversation history: {e}")
            return f"Error accessing conversation history: {str(e)}"

    def _format_messages_for_ai(
        self, messages: list[tuple[Any, bool]], format: str = "simple"
    ) -> str:
        """Format messages for AI consumption.

        Args:
            messages: List of (message, is_read) tuples
            format: "simple" or "detailed"

        Returns:
            Formatted string suitable for DSPy modules
        """
        if not messages:
            return "No conversation history available"

        formatted_lines = ["=== Conversation History ==="]

        for msg, is_read in messages:
            try:
                # Extract message details - handle Mail dataclass objects
                if hasattr(msg, "from_address"):  # It's a Mail dataclass
                    from_addr = msg.from_address
                    subject = msg.subject
                    body = msg.body
                    timestamp = (
                        msg.timestamp.isoformat()
                        if hasattr(msg.timestamp, "isoformat")
                        else str(msg.timestamp)
                    )
                elif hasattr(msg, "get"):  # It's a dict
                    from_addr = msg.get("from", "unknown")
                    subject = msg.get("subject", "no subject")
                    body = msg.get("body", "")
                    timestamp = msg.get("timestamp", "")
                else:  # Unknown format
                    from_addr = "unknown"
                    subject = "unknown format"
                    body = str(msg)
                    timestamp = ""

                if format == "simple":
                    # Concise format for DSPy modules - but show full body for context
                    status = "[READ]" if is_read else "[UNREAD]"
                    # Don't truncate the body in working memory - the AI needs to see it all
                    formatted_lines.append(
                        f"{status} From: {from_addr} | Subject: {subject} | Body: {body}"
                    )
                else:
                    # Detailed format
                    formatted_lines.append(
                        f"\n--- Message {'(read)' if is_read else '(unread)'} ---"
                    )
                    formatted_lines.append(f"From: {from_addr}")
                    if subject:
                        formatted_lines.append(f"Subject: {subject}")
                    if timestamp:
                        formatted_lines.append(f"Time: {timestamp}")
                    formatted_lines.append(f"Body: {body}")

            except Exception as e:
                logger.debug(f"Error formatting message: {e}")
                formatted_lines.append(f"[Error formatting message: {e}]")

        return "\n".join(formatted_lines)

    def get_messages_by_sender(self, sender_email: str, limit: int = 5) -> str:
        """Get messages from a specific sender.

        Args:
            sender_email: Email address of the sender
            limit: Maximum number of messages

        Returns:
            Formatted messages from that sender
        """
        if not self.agent_email:
            return "No agent email configured"

        try:
            from mind_swarm.communication.mailbox import get_mailbox

            mailbox = get_mailbox()

            # Get messages and filter by sender
            # TODO: This needs mailbox enhancement for filtering
            messages = mailbox.check_mail(self.agent_email)

            sender_messages = []
            for msg in messages:
                if msg.from_address == sender_email:
                    sender_messages.append((msg, False))
                    if len(sender_messages) >= limit:
                        break

            if not sender_messages:
                return f"No messages from {sender_email}"

            return self._format_messages_for_ai(sender_messages, "simple")

        except Exception as e:
            logger.warning(f"Failed to get messages by sender: {e}")
            return f"Error getting messages from {sender_email}: {str(e)}"
