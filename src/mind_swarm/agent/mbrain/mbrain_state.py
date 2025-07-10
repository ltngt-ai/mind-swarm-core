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
from mind_swarm.agent.memory.hierarchical_memory import HierarchicalMemory
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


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
    """Unified state for all brains in an M-Brain agent with memory curation."""

    def __init__(
        self,
        memory_curator: MBrainMemoryCurator | None = None,
        hierarchical_memory: HierarchicalMemory | None = None,
        model_name: str | None = None,
        context_length: int | None = None,
    ) -> None:
        """Initialize M-Brain state with optional memory systems.

        Args:
            memory_curator: Optional memory curator instance
            hierarchical_memory: Optional hierarchical memory instance
            model_name: The AI model being used (for context size lookup)
            context_length: Override context length if known
        """
        self.task = TaskState()
        self.knowledge = KnowledgeState()
        self.execution = ExecutionState()
        self.shared = SharedMemory()

        # Per-brain working memory
        self.brain_memory: dict[str, dict[str, Any]] = {}

        # Transition history
        self.transitions: list[BrainTransition] = []

        # Current brain
        self.current_brain: str | None = None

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

    def curate_memory_for_brain(
        self,
        brain_role: str,
        task: str,
        mail_content: dict[str, Any] | None = None,
        static_memory: dict[str, Any] | None = None,
        include_historical: bool = True,
    ) -> CuratedMemory:
        """Curate memory specifically for a brain role."""
        static_memory = static_memory or {}

        # Sync hierarchical memory with current state
        self.hierarchical_integration.sync_with_mbrain_state(self)

        # Initialize memory curator with hierarchical memory
        self.memory_curator.hierarchical_memory = self.hierarchical_integration.memory

        if brain_role == "knowledge":
            # Knowledge brain needs task, mail, and static knowledge
            curated = self.memory_curator.curate_for_knowledge_brain(
                task=task,
                mail_content=mail_content or {},
                static_memory=static_memory,
                mbrain_state=self,
                budget=self.memory_budget,
            )
        elif brain_role == "doer":
            # Doer brain needs actionable knowledge and execution context
            knowledge_insights = self.knowledge.relevant_knowledge
            curated = self.memory_curator.curate_for_doer_brain(
                task=task,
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
                    content=f"Task: {task}",
                    priority=MemoryPriority.CRITICAL,
                    source="task",
                    token_count=self.memory_curator.token_counter.count_tokens(task),
                )
            )

        # Add historical context if requested and space permits
        if (
            include_historical
            and curated.total_tokens
            < self.memory_budget.user_tokens * 0.9  # 90% threshold to leave space
        ):
            historical_items = self.hierarchical_integration.extract_historical_context(
                task, limit=3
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
        task = self.task.task_description or "Unknown task"
        return self.hierarchical_integration.log_brain_execution(
            brain_name=brain_name,
            task=task,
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
