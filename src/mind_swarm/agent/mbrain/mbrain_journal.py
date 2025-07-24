"""M-Brain journal for structured logging.

Provides structured logging of M-brain execution instead of text dumps.
Captures brain transitions, tool executions, state changes, and decisions.
"""

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class JournalEntry:
    """Base class for journal entries."""

    timestamp: datetime = field(default_factory=datetime.now)
    entry_type: str = ""
    brain_name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        data = asdict(self)
        data["timestamp"] = self.timestamp.isoformat()
        return data


@dataclass
class BrainActivation(JournalEntry):
    """Records when a brain is activated."""

    entry_type: str = field(default="brain_activation", init=False)
    message: str = ""
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolExecution(JournalEntry):
    """Records tool execution within a brain."""

    entry_type: str = field(default="tool_execution", init=False)
    tool_name: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    result: Any = None
    success: bool = True
    duration_ms: int | None = None


@dataclass
class StateChange(JournalEntry):
    """Records significant state changes."""

    entry_type: str = field(default="state_change", init=False)
    state_type: str = ""  # task, knowledge, execution, shared
    change_description: str = ""
    old_value: Any = None
    new_value: Any = None


@dataclass
class BrainDecisionEntry(JournalEntry):
    """Records brain decisions."""

    entry_type: str = field(default="brain_decision", init=False)
    decision: str = ""  # continue, transition, complete
    next_brain: str | None = None
    reasoning: str = ""
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class KnowledgeDiscovery(JournalEntry):
    """Records knowledge pack discoveries."""

    entry_type: str = field(default="knowledge_discovery", init=False)
    pack_id: str = ""
    relevance_score: float = 0.0
    sections_expanded: list[str] = field(default_factory=list)
    key_insights: list[str] = field(default_factory=list)


@dataclass
class ErrorEntry(JournalEntry):
    """Records errors and exceptions."""

    entry_type: str = field(default="error", init=False)
    error_type: str = ""
    error_message: str = ""
    stack_trace: str | None = None
    recovery_action: str | None = None


class MBrainJournal:
    """Structured journal for M-brain execution."""

    def __init__(
        self, subspace_name: str, agent_id: str, journal_dir: Path | None = None
    ) -> None:
        """Initialize the journal."""
        self.subspace_name = subspace_name
        self.agent_id = agent_id
        self.entries: list[JournalEntry] = []

        # Set journal directory
        if journal_dir:
            self.journal_dir = journal_dir
        else:
            # Use PathManager for system fallback journals directory
            try:
                from mind_swarm.services.path_manager import get_path_manager

                path_manager = get_path_manager()
                self.journal_dir = path_manager.get_system_fallback_journals_path()
            except Exception:
                # Ultimate fallback if PathManager not available
                self.journal_dir = Path.home() / ".mind-swarm" / "journals"

        self.journal_dir.mkdir(parents=True, exist_ok=True)

        # Create session file
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.journal_file = (
            self.journal_dir / f"{subspace_name}_{agent_id}_{self.session_id}.journal"
        )

        logger.info(f"M-Brain journal initialized: {self.journal_file}")

    def add_entry(self, entry: JournalEntry) -> None:
        """Add an entry to the journal."""
        self.entries.append(entry)

        # Write to file immediately
        self._append_to_file(entry)

        # Also log for debugging
        logger.debug(f"Journal entry: {entry.entry_type} - {entry}")

    def brain_activated(
        self, brain_name: str, message: str, context: dict[str, Any] | None = None
    ) -> None:
        """Record brain activation."""
        entry = BrainActivation(
            brain_name=brain_name,
            message=message,
            context=context or {},
        )
        self.add_entry(entry)

    def tool_executed(
        self,
        brain_name: str,
        tool_name: str,
        arguments: dict[str, Any],
        result: Any,
        success: bool = True,
        duration_ms: int | None = None,
    ) -> None:
        """Record tool execution."""
        entry = ToolExecution(
            brain_name=brain_name,
            tool_name=tool_name,
            arguments=arguments,
            result=result,
            success=success,
            duration_ms=duration_ms,
        )
        self.add_entry(entry)

    def state_changed(
        self,
        brain_name: str,
        state_type: str,
        change_description: str,
        old_value: Any = None,
        new_value: Any = None,
    ) -> None:
        """Record state change."""
        entry = StateChange(
            brain_name=brain_name,
            state_type=state_type,
            change_description=change_description,
            old_value=old_value,
            new_value=new_value,
        )
        self.add_entry(entry)

    def brain_decision(
        self,
        brain_name: str,
        decision: str,
        next_brain: str | None = None,
        reasoning: str = "",
        context: dict[str, Any] | None = None,
    ) -> None:
        """Record brain decision."""
        entry = BrainDecisionEntry(
            brain_name=brain_name,
            decision=decision,
            next_brain=next_brain,
            reasoning=reasoning,
            context=context or {},
        )
        self.add_entry(entry)

    def knowledge_discovered(
        self,
        brain_name: str,
        pack_id: str,
        relevance_score: float,
        sections_expanded: list[str] | None = None,
        key_insights: list[str] | None = None,
    ) -> None:
        """Record knowledge discovery."""
        entry = KnowledgeDiscovery(
            brain_name=brain_name,
            pack_id=pack_id,
            relevance_score=relevance_score,
            sections_expanded=sections_expanded or [],
            key_insights=key_insights or [],
        )
        self.add_entry(entry)

    def error_occurred(
        self,
        brain_name: str,
        error_type: str,
        error_message: str,
        stack_trace: str | None = None,
        recovery_action: str | None = None,
    ) -> None:
        """Record error."""
        entry = ErrorEntry(
            brain_name=brain_name,
            error_type=error_type,
            error_message=error_message,
            stack_trace=stack_trace,
            recovery_action=recovery_action,
        )
        self.add_entry(entry)

    def get_entries_by_type(self, entry_type: str) -> list[JournalEntry]:
        """Get all entries of a specific type."""
        return [e for e in self.entries if e.entry_type == entry_type]

    def get_entries_by_brain(self, brain_name: str) -> list[JournalEntry]:
        """Get all entries for a specific brain."""
        return [e for e in self.entries if e.brain_name == brain_name]

    def get_execution_summary(self) -> dict[str, Any]:
        """Get a summary of the execution."""
        tool_executions = self.get_entries_by_type("tool_execution")
        brain_decisions = self.get_entries_by_type("brain_decision")
        errors = self.get_entries_by_type("error")

        # Calculate tool stats
        tool_stats = {}
        for entry in tool_executions:
            tool_name = entry.tool_name  # type: ignore
            if tool_name not in tool_stats:
                tool_stats[tool_name] = {"count": 0, "success": 0, "failed": 0}
            tool_stats[tool_name]["count"] += 1
            if entry.success:  # type: ignore
                tool_stats[tool_name]["success"] += 1
            else:
                tool_stats[tool_name]["failed"] += 1

        # Get brain activation sequence
        brain_sequence: list[str] = []
        for entry in self.entries:
            if entry.entry_type == "brain_activation" and entry.brain_name:
                if not brain_sequence or brain_sequence[-1] != entry.brain_name:
                    brain_sequence.append(entry.brain_name)

        return {
            "session_id": self.session_id,
            "total_entries": len(self.entries),
            "brain_sequence": brain_sequence,
            "tool_stats": tool_stats,
            "total_tools_executed": len(tool_executions),
            "total_decisions": len(brain_decisions),
            "total_errors": len(errors),
            "start_time": self.entries[0].timestamp.isoformat()
            if self.entries
            else None,
            "end_time": self.entries[-1].timestamp.isoformat()
            if self.entries
            else None,
        }

    def _append_to_file(self, entry: JournalEntry) -> None:
        """Append entry to journal file."""
        try:
            with open(self.journal_file, "a") as f:
                json.dump(entry.to_dict(), f)
                f.write("\n")
        except Exception as e:
            logger.error(f"Failed to write journal entry: {e}")

    def save_summary(self) -> None:
        """Save execution summary to a separate file."""
        summary = self.get_execution_summary()
        summary_file = self.journal_file.with_suffix(".summary.json")

        try:
            with open(summary_file, "w") as f:
                json.dump(summary, f, indent=2)
            logger.info(f"Saved journal summary to {summary_file}")
        except Exception as e:
            logger.error(f"Failed to save journal summary: {e}")
