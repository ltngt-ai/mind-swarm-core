"""Enhanced M-Brain journal for comprehensive structured logging.

This extends the basic journal to capture ALL data from narrative logs in a structured format,
enabling better analysis and visualization.
"""

from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from mind_swarm.agent.mbrain.mbrain_journal import JournalEntry, MBrainJournal
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class LLMCall(JournalEntry):
    """Records LLM/model calls with full context."""

    entry_type: str = field(default="llm_call", init=False)
    model: str = ""
    module_context: str = ""  # Which module triggered the call
    prompt: str = ""
    response: str = ""
    temperature: float = 0.0
    max_tokens: int | None = None
    tokens_used: dict[str, int] = field(
        default_factory=dict
    )  # prompt, completion, total
    duration_ms: int | None = None
    error: str | None = None


@dataclass
class MemorySnapshot(JournalEntry):
    """Records memory state at key points."""

    entry_type: str = field(default="memory_snapshot", init=False)
    memory_type: str = ""  # working, episodic, knowledge, shared
    total_tokens: int = 0
    memory_entries: list[dict[str, Any]] = field(default_factory=list)
    curation_applied: bool = False
    curation_summary: str | None = None


@dataclass
class MessageReceived(JournalEntry):
    """Records incoming messages/mail."""

    entry_type: str = field(default="message_received", init=False)
    from_agent: str = ""
    to_agent: str = ""
    subject: str = ""
    body: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    attachments: list[str] = field(default_factory=list)


@dataclass
class AgentThought(JournalEntry):
    """Records agent's internal monologue/reasoning."""

    entry_type: str = field(default="agent_thought", init=False)
    thought_type: str = ""  # reasoning, planning, reflection, decision
    content: str = ""
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class ContextUpdate(JournalEntry):
    """Records changes to agent context."""

    entry_type: str = field(default="context_update", init=False)
    context_type: str = ""  # task, knowledge, execution, shared
    key: str = ""
    old_value: Any = None
    new_value: Any = None
    reason: str = ""


@dataclass
class TaskListUpdate(JournalEntry):
    """Records task list changes."""

    entry_type: str = field(default="task_list_update", init=False)
    operation: str = ""  # add, remove, update, reorder
    task_id: str | None = None
    task_description: str = ""
    old_state: dict[str, Any] | None = None
    new_state: dict[str, Any] | None = None
    full_task_list: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class SessionMetadata(JournalEntry):
    """Records session-level metadata."""

    entry_type: str = field(default="session_metadata", init=False)
    agent_email: str = ""
    agent_type: str = ""
    project_id: str = ""
    session_id: str = ""
    start_time: datetime = field(default_factory=datetime.now)
    brain_config: list[dict[str, Any]] = field(default_factory=list)
    tool_sets: list[str] = field(default_factory=list)
    knowledge_packs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary with proper datetime serialization."""
        data = super().to_dict()
        if isinstance(data.get("start_time"), datetime):
            data["start_time"] = data["start_time"].isoformat()
        return data


class EnhancedMBrainJournal(MBrainJournal):
    """Enhanced journal that captures comprehensive structured data."""

    def __init__(
        self,
        project_id: str,
        agent_id: str,
        agent_email: str = "",
        agent_type: str = "",
        journal_dir: Path | None = None,
    ):
        """Initialize enhanced journal with metadata."""
        super().__init__(project_id, agent_id, journal_dir)

        self.agent_email = agent_email
        self.agent_type = agent_type

        # Track current state for delta calculations
        self._current_memory_state: dict[str, Any] = {}
        self._current_context: dict[str, Any] = {}
        self._current_task_list: list[dict[str, Any]] = []

        # Add session metadata as first entry
        self.session_started(agent_email, agent_type)

    def session_started(
        self,
        agent_email: str,
        agent_type: str,
        brain_config: list[dict[str, Any]] | None = None,
        tool_sets: list[str] | None = None,
        knowledge_packs: list[str] | None = None,
    ) -> None:
        """Record session start with full metadata."""
        entry = SessionMetadata(
            agent_email=agent_email,
            agent_type=agent_type,
            project_id=self.project_id,
            session_id=self.session_id,
            brain_config=brain_config or [],
            tool_sets=tool_sets or [],
            knowledge_packs=knowledge_packs or [],
        )
        self.add_entry(entry)

    def llm_call(
        self,
        brain_name: str,
        model: str,
        module_context: str,
        prompt: str,
        response: str,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        tokens_used: dict[str, int] | None = None,
        duration_ms: int | None = None,
        error: str | None = None,
    ) -> None:
        """Record LLM call with full details."""
        entry = LLMCall(
            brain_name=brain_name,
            model=model,
            module_context=module_context,
            prompt=prompt,
            response=response,
            temperature=temperature,
            max_tokens=max_tokens,
            tokens_used=tokens_used or {},
            duration_ms=duration_ms,
            error=error,
        )
        self.add_entry(entry)

    def memory_snapshot(
        self,
        brain_name: str,
        memory_type: str,
        total_tokens: int,
        memory_entries: list[dict[str, Any]],
        curation_applied: bool = False,
        curation_summary: str | None = None,
    ) -> None:
        """Record memory state snapshot."""
        entry = MemorySnapshot(
            brain_name=brain_name,
            memory_type=memory_type,
            total_tokens=total_tokens,
            memory_entries=memory_entries,
            curation_applied=curation_applied,
            curation_summary=curation_summary,
        )
        self.add_entry(entry)

        # Update current state for delta tracking
        if brain_name not in self._current_memory_state:
            self._current_memory_state[brain_name] = {}
        self._current_memory_state[brain_name][memory_type] = {
            "total_tokens": total_tokens,
            "entry_count": len(memory_entries),
        }

    def message_received(
        self,
        from_agent: str,
        to_agent: str,
        subject: str,
        body: str,
        metadata: dict[str, Any] | None = None,
        attachments: list[str] | None = None,
    ) -> None:
        """Record incoming message."""
        entry = MessageReceived(
            from_agent=from_agent,
            to_agent=to_agent,
            subject=subject,
            body=body,
            metadata=metadata or {},
            attachments=attachments or [],
        )
        self.add_entry(entry)

    def agent_thought(
        self,
        brain_name: str,
        thought_type: str,
        content: str,
        context: dict[str, Any] | None = None,
    ) -> None:
        """Record agent's internal thoughts."""
        entry = AgentThought(
            brain_name=brain_name,
            thought_type=thought_type,
            content=content,
            context=context or {},
        )
        self.add_entry(entry)

    def context_updated(
        self,
        brain_name: str,
        context_type: str,
        key: str,
        old_value: Any,
        new_value: Any,
        reason: str = "",
    ) -> None:
        """Record context changes."""
        entry = ContextUpdate(
            brain_name=brain_name,
            context_type=context_type,
            key=key,
            old_value=old_value,
            new_value=new_value,
            reason=reason,
        )
        self.add_entry(entry)

        # Update current context
        if brain_name not in self._current_context:
            self._current_context[brain_name] = {}
        if context_type not in self._current_context[brain_name]:
            self._current_context[brain_name][context_type] = {}
        self._current_context[brain_name][context_type][key] = new_value

    def task_list_updated(
        self,
        brain_name: str,
        operation: str,
        task_id: str | None = None,
        task_description: str = "",
        old_state: dict[str, Any] | None = None,
        new_state: dict[str, Any] | None = None,
        full_task_list: list[dict[str, Any]] | None = None,
    ) -> None:
        """Record task list changes."""
        entry = TaskListUpdate(
            brain_name=brain_name,
            operation=operation,
            task_id=task_id,
            task_description=task_description,
            old_state=old_state,
            new_state=new_state,
            full_task_list=full_task_list or self._current_task_list,
        )
        self.add_entry(entry)

        # Update current task list
        if full_task_list is not None:
            self._current_task_list = full_task_list

    def get_enhanced_summary(self) -> dict[str, Any]:
        """Get enhanced execution summary with more details."""
        base_summary = self.get_execution_summary()

        # Add enhanced statistics
        llm_calls = self.get_entries_by_type("llm_call")
        memory_snapshots = self.get_entries_by_type("memory_snapshot")
        thoughts = self.get_entries_by_type("agent_thought")
        messages = self.get_entries_by_type("message_received")

        # Calculate token usage
        total_tokens = 0
        tokens_by_brain: dict[str, int] = {}
        for call in llm_calls:
            if hasattr(call, "tokens_used") and "total" in call.tokens_used:
                total_tokens += call.tokens_used["total"]
                brain = call.brain_name or "unknown"
                tokens_by_brain[brain] = (
                    tokens_by_brain.get(brain, 0) + call.tokens_used["total"]
                )

        # Get thought distribution
        thought_types: dict[str, int] = {}
        for thought in thoughts:
            if hasattr(thought, "thought_type"):
                thought_type = thought.thought_type
                thought_types[thought_type] = thought_types.get(thought_type, 0) + 1

        enhanced_summary = {
            **base_summary,
            "llm_statistics": {
                "total_calls": len(llm_calls),
                "total_tokens": total_tokens,
                "tokens_by_brain": tokens_by_brain,
            },
            "memory_statistics": {
                "total_snapshots": len(memory_snapshots),
                "snapshots_by_type": self._count_by_attribute(
                    memory_snapshots, "memory_type"
                ),
            },
            "thought_statistics": {
                "total_thoughts": len(thoughts),
                "thought_types": thought_types,
            },
            "communication_statistics": {
                "messages_received": len(messages),
            },
            "session_metadata": self._get_session_metadata(),
        }

        return enhanced_summary

    def _count_by_attribute(
        self, entries: list[JournalEntry], attribute: str
    ) -> dict[str, int]:
        """Count entries by a specific attribute."""
        counts: dict[str, int] = {}
        for entry in entries:
            if hasattr(entry, attribute):
                value = getattr(entry, attribute)
                counts[value] = counts.get(value, 0) + 1
        return counts

    def _get_session_metadata(self) -> dict[str, Any] | None:
        """Get session metadata if available."""
        metadata_entries = self.get_entries_by_type("session_metadata")
        if metadata_entries:
            return asdict(metadata_entries[0])
        return None

    def export_for_viewer(self) -> dict[str, Any]:
        """Export journal data in a format optimized for the viewer."""
        return {
            "metadata": {
                "project_id": self.project_id,
                "agent_id": self.agent_id,
                "agent_email": self.agent_email,
                "agent_type": self.agent_type,
                "session_id": self.session_id,
                "journal_file": str(self.journal_file),
            },
            "summary": self.get_enhanced_summary(),
            "entries": [entry.to_dict() for entry in self.entries],
            "current_state": {
                "memory": self._current_memory_state,
                "context": self._current_context,
                "tasks": self._current_task_list,
            },
        }
