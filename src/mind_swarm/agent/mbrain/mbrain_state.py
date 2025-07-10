"""M-Brain state management.

Provides unified state across all brains with specialized views.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional


@dataclass
class TaskState:
    """State related to the current task."""

    original_message: str = ""
    task_description: str = ""
    task_status: str = "new"  # new, in_progress, complete
    task_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class KnowledgeState:
    """State related to knowledge gathering."""

    searched_packs: set[str] = field(default_factory=set)
    expanded_packs: set[str] = field(default_factory=set)
    relevant_knowledge: dict[str, Any] = field(default_factory=dict)
    missing_information: list[str] = field(default_factory=list)
    search_history: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ExecutionState:
    """State related to task execution."""

    tools_executed: list[dict[str, Any]] = field(default_factory=list)
    execution_results: dict[str, Any] = field(default_factory=dict)
    errors: list[dict[str, Any]] = field(default_factory=list)
    final_response: Optional[str] = None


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
        self._data: dict[str, Any] = {}

    def set(self, key: str, value: Any) -> None:
        """Set a value in shared memory."""
        self._data[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        """Get a value from shared memory."""
        return self._data.get(key, default)

    def update(self, data: dict[str, Any]) -> None:
        """Update multiple values."""
        self._data.update(data)

    def clear(self) -> None:
        """Clear all shared memory."""
        self._data.clear()


class MBrainState:
    """Unified state for all brains in an M-Brain agent."""

    def __init__(self) -> None:
        """Initialize M-Brain state."""
        self.task = TaskState()
        self.knowledge = KnowledgeState()
        self.execution = ExecutionState()
        self.shared = SharedMemory()

        # Per-brain working memory
        self.brain_memory: dict[str, dict[str, Any]] = {}

        # Transition history
        self.transitions: list[BrainTransition] = []

        # Current brain
        self.current_brain: Optional[str] = None

    def get_brain_view(self, brain_role: str) -> dict[str, Any]:
        """Get a focused view of state for a specific brain.

        Different brains see different aspects of the state:
        - Knowledge brain: task, knowledge, shared
        - Doer brain: task, execution, shared, relevant knowledge
        """
        view = {
            "task": self.task,
            "shared": self.shared,
            "current_brain": self.current_brain,
        }

        if brain_role == "knowledge":
            view["knowledge"] = self.knowledge
            view["working_memory"] = self.brain_memory.get("knowledge", {})
        elif brain_role == "doer":
            view["execution"] = self.execution
            view["relevant_knowledge"] = self.knowledge.relevant_knowledge
            view["working_memory"] = self.brain_memory.get("doer", {})
        else:
            # Future brain types get appropriate views
            view["working_memory"] = self.brain_memory.get(brain_role, {})

        return view

    def record_transition(self, from_brain: str, to_brain: str, reason: str) -> None:
        """Record a brain transition."""
        transition = BrainTransition(
            from_brain=from_brain, to_brain=to_brain, reason=reason
        )
        self.transitions.append(transition)
        self.current_brain = to_brain

    def get_brain_memory(self, brain_role: str) -> dict[str, Any]:
        """Get working memory for a specific brain."""
        if brain_role not in self.brain_memory:
            self.brain_memory[brain_role] = {}
        return self.brain_memory[brain_role]

    def add_tool_execution(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        result: Any,
        success: bool = True,
    ) -> None:
        """Record a tool execution."""
        self.execution.tools_executed.append(
            {
                "tool": tool_name,
                "arguments": arguments,
                "result": result,
                "success": success,
                "timestamp": datetime.now(),
            }
        )

    def add_knowledge_search(
        self, search_type: str, query: str, results: list[Any]
    ) -> None:
        """Record a knowledge search."""
        self.knowledge.search_history.append(
            {
                "type": search_type,
                "query": query,
                "results": results,
                "timestamp": datetime.now(),
            }
        )

    def mark_pack_expanded(self, pack_id: str) -> None:
        """Mark a knowledge pack as expanded."""
        self.knowledge.expanded_packs.add(pack_id)

    def is_pack_expanded(self, pack_id: str) -> bool:
        """Check if a pack has been expanded."""
        return pack_id in self.knowledge.expanded_packs
