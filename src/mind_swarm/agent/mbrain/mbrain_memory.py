"""Enhanced memory system for M-Brain agents.

This module provides intelligent memory curation, priority management,
and token counting for the M-brain architecture.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum
from typing import Any

from tiktoken import encoding_for_model

from mind_swarm.agent.mbrain.constants import DEFAULT_CONTEXT_LENGTH
from mind_swarm.agent.mbrain.types import StaticMemory
from mind_swarm.agent.memory.hierarchical_memory import (
    EventType,
    FeatureStatus,
    HierarchicalMemory,
)
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class MemoryPriority(IntEnum):
    """Priority levels for memory items."""

    CRITICAL = 1  # Must include (task requirements, sender info, etc.)
    IMPORTANT = 2  # Should include (relevant knowledge, recent decisions)
    SUPPLEMENTAL = 3  # Nice to have (historical context, examples)
    ARCHIVAL = 4  # Only if space permits (old events, detailed history)


@dataclass
class MemoryItem:
    """A single item in memory with priority and metadata."""

    content: str
    priority: MemoryPriority
    source: str  # Where this came from (mail, knowledge pack, event, etc.)
    timestamp: datetime = field(default_factory=datetime.now)
    token_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    relevance_score: float = 1.0  # 0-1 score for relevance to current task


@dataclass
class MemoryBudget:
    """Token budget allocation using percentages for model flexibility."""

    # Percentage allocations (must sum to 100%)
    system_percent: float = 25.0  # Reserved for system prompts
    critical_percent: float = 25.0  # Reserved for critical items
    important_percent: float = 25.0  # Reserved for important items
    supplemental_percent: float = 18.75  # For supplemental items
    archival_percent: float = 6.25  # For archival items

    # Total context window size (can be overridden per model)
    total_context_tokens: int = DEFAULT_CONTEXT_LENGTH  # Default 8k context

    def __post_init__(self) -> None:
        """Validate percentage allocations."""
        total = (
            self.system_percent
            + self.critical_percent
            + self.important_percent
            + self.supplemental_percent
            + self.archival_percent
        )
        if abs(total - 100.0) > 0.01:
            logger.warning(f"Memory budget percentages sum to {total}%, not 100%")

    @property
    def system_tokens(self) -> int:
        """Calculate system token allocation."""
        return int(self.total_context_tokens * (self.system_percent / 100))

    @property
    def critical_tokens(self) -> int:
        """Calculate critical token allocation."""
        return int(self.total_context_tokens * (self.critical_percent / 100))

    @property
    def important_tokens(self) -> int:
        """Calculate important token allocation."""
        return int(self.total_context_tokens * (self.important_percent / 100))

    @property
    def supplemental_tokens(self) -> int:
        """Calculate supplemental token allocation."""
        return int(self.total_context_tokens * (self.supplemental_percent / 100))

    @property
    def archival_tokens(self) -> int:
        """Calculate archival token allocation."""
        return int(self.total_context_tokens * (self.archival_percent / 100))

    @property
    def user_tokens(self) -> int:
        """Total tokens available for user memory."""
        return self.total_context_tokens - self.system_tokens

    def with_context_size(self, context_tokens: int) -> "MemoryBudget":
        """Create a new budget with different context window size."""
        return MemoryBudget(
            system_percent=self.system_percent,
            critical_percent=self.critical_percent,
            important_percent=self.important_percent,
            supplemental_percent=self.supplemental_percent,
            archival_percent=self.archival_percent,
            total_context_tokens=context_tokens,
        )


@dataclass
class CuratedMemory:
    """Curated memory ready for a brain."""

    items: list[MemoryItem] = field(default_factory=list)
    total_tokens: int = 0
    synopsis: str | None = None
    curation_metadata: dict[str, Any] = field(default_factory=dict)

    def add_item(self, item: MemoryItem) -> bool:
        """Add an item if it fits within budget."""
        self.items.append(item)
        self.total_tokens += item.token_count
        return True

    def to_prompt(self) -> str:
        """Convert to a prompt string."""
        parts = []

        if self.synopsis:
            parts.append(f"## Context Synopsis\n{self.synopsis}\n")

        # Group by priority
        for priority in MemoryPriority:
            priority_items = [item for item in self.items if item.priority == priority]
            if priority_items:
                parts.append(f"\n## {priority.name.title()} Information")
                for item in priority_items:
                    parts.append(f"\n{item.content}")

        return "\n".join(parts)


class MemoryTokenCounter:
    """Handles token counting for memory items."""

    def __init__(self, model: str = "gpt-4") -> None:
        """Initialize with a specific model's tokenizer."""
        try:
            self.encoding = encoding_for_model(model)
        except Exception:
            # Fallback to cl100k_base encoding
            import tiktoken

            self.encoding = tiktoken.get_encoding("cl100k_base")

    def count_tokens(self, text: str) -> int:
        """Count tokens in a text string."""
        return len(self.encoding.encode(text))


class MBrainMemoryCurator:
    """Intelligent memory curator for M-Brain agents."""

    def __init__(
        self,
        hierarchical_memory: HierarchicalMemory | None = None,
        token_counter: MemoryTokenCounter | None = None,
    ) -> None:
        """Initialize the memory curator."""
        self.hierarchical_memory = hierarchical_memory or HierarchicalMemory()
        self.token_counter = token_counter or MemoryTokenCounter()

    def curate_for_knowledge_brain(
        self,
        context: str,
        mail_content: dict[str, Any],
        static_memory: StaticMemory,
        mbrain_state: Any,
        budget: MemoryBudget | None = None,
    ) -> CuratedMemory:
        """Curate memory specifically for a knowledge brain."""
        budget = budget or MemoryBudget()
        curated = CuratedMemory()

        # 1. Add critical information
        self._add_critical_items(curated, context, mail_content, budget)

        # 2. Add relevant knowledge from static memory
        self._add_static_knowledge(curated, static_memory, context, budget)

        # 3. Add working memory context
        self._add_working_memory(curated, mbrain_state, budget)

        # 4. Add relevant historical context if space permits
        self._add_historical_context(curated, context, budget)

        # 5. Add notepad context if available
        self._add_notepad_context(curated, mbrain_state, "knowledge", budget)

        # 6. Generate synopsis if needed
        if curated.total_tokens > budget.user_tokens * 0.8:
            curated.synopsis = self._generate_synopsis(curated.items)

        return curated

    def curate_for_doer_brain(
        self,
        context: str,
        knowledge_insights: dict[str, Any],
        static_memory: StaticMemory,
        mbrain_state: Any,
        budget: MemoryBudget | None = None,
    ) -> CuratedMemory:
        """Curate memory specifically for a doer brain."""
        budget = budget or MemoryBudget()
        curated = CuratedMemory()

        # 1. Add actionable knowledge as critical
        if knowledge_insights:
            actionable = knowledge_insights.get("actionable_knowledge", "")
            if actionable:
                self._add_memory_item(
                    curated,
                    f"## Actionable Knowledge\n{actionable}",
                    MemoryPriority.CRITICAL,
                    "knowledge_brain",
                    budget,
                )

        # 2. Add required parameters
        required_params = knowledge_insights.get("required_parameters", {})
        if required_params:
            # Handle case where required_parameters might be a string
            if isinstance(required_params, str):
                param_text = required_params
            else:
                param_text = "\n".join(
                    [f"- {k}: {v}" for k, v in required_params.items()]
                )
            self._add_memory_item(
                curated,
                f"## Required Parameters\n{param_text}",
                MemoryPriority.CRITICAL,
                "knowledge_brain",
                budget,
            )

        # 3. Add execution context from state
        self._add_execution_context(curated, mbrain_state, budget)

        # 4. Add relevant tools and capabilities
        self._add_tool_context(curated, static_memory, budget)

        # 5. Add notepad context
        self._add_notepad_context(curated, mbrain_state, "doer", budget)

        return curated

    def _add_critical_items(
        self,
        curated: CuratedMemory,
        context: str,
        mail_content: dict[str, Any],
        budget: MemoryBudget,
    ) -> None:
        """Add critical items like context and mail content."""
        # Context description
        self._add_memory_item(
            curated,
            f"## Context\n{context}",
            MemoryPriority.CRITICAL,
            "context",
            budget,
        )

        # Mail content
        if mail_content:
            mail_text = self._format_mail_content(mail_content)
            self._add_memory_item(
                curated, mail_text, MemoryPriority.CRITICAL, "mail", budget
            )

    def _add_memory_item(
        self,
        curated: CuratedMemory,
        content: str,
        priority: MemoryPriority,
        source: str,
        budget: MemoryBudget,
        relevance: float = 1.0,
    ) -> bool:
        """Add a memory item with token counting and budget checking."""
        token_count = self.token_counter.count_tokens(content)

        # Check if it fits in budget
        priority_budget = self._get_priority_budget(priority, budget)
        priority_used = sum(
            item.token_count for item in curated.items if item.priority == priority
        )

        if priority_used + token_count > priority_budget:
            logger.debug(
                f"Memory item exceeds budget for {priority.name}",
                tokens_needed=token_count,
                tokens_available=priority_budget - priority_used,
            )
            return False

        item = MemoryItem(
            content=content,
            priority=priority,
            source=source,
            token_count=token_count,
            relevance_score=relevance,
        )

        return curated.add_item(item)

    def _get_priority_budget(
        self, priority: MemoryPriority, budget: MemoryBudget
    ) -> int:
        """Get token budget for a priority level."""
        if priority == MemoryPriority.CRITICAL:
            return budget.critical_tokens
        elif priority == MemoryPriority.IMPORTANT:
            return budget.important_tokens
        elif priority == MemoryPriority.SUPPLEMENTAL:
            return budget.supplemental_tokens
        else:
            return budget.archival_tokens

    def _format_mail_content(self, mail_content: dict[str, Any]) -> str:
        """Format mail content for memory."""
        parts = ["## Original Mail"]
        if "from" in mail_content:
            parts.append(f"From: {mail_content['from']}")
        if "subject" in mail_content:
            parts.append(f"Subject: {mail_content['subject']}")
        if "body" in mail_content:
            parts.append(f"\n{mail_content['body']}")
        return "\n".join(parts)

    def _add_static_knowledge(
        self,
        curated: CuratedMemory,
        static_memory: StaticMemory,
        context: str,
        budget: MemoryBudget,
    ) -> None:
        """Add relevant static knowledge."""
        expanded_knowledge = static_memory.get("expanded_knowledge", "")
        if expanded_knowledge:
            # In a real implementation, we would score relevance
            # For now, add as important
            self._add_memory_item(
                curated,
                expanded_knowledge,
                MemoryPriority.IMPORTANT,
                "static_knowledge",
                budget,
            )

    def _add_working_memory(
        self, curated: CuratedMemory, mbrain_state: Any, budget: MemoryBudget
    ) -> None:
        """Add relevant working memory."""
        # Add recent knowledge searches
        if hasattr(mbrain_state, "knowledge") and mbrain_state.knowledge.search_history:
            recent_searches = mbrain_state.knowledge.search_history[-3:]
            if recent_searches:
                search_text = "## Recent Knowledge Searches\n"
                for search in recent_searches:
                    search_text += f"- {search.get('query', 'Unknown query')}\n"
                self._add_memory_item(
                    curated,
                    search_text,
                    MemoryPriority.SUPPLEMENTAL,
                    "working_memory",
                    budget,
                )

    def _add_execution_context(
        self, curated: CuratedMemory, mbrain_state: Any, budget: MemoryBudget
    ) -> None:
        """Add execution context for doer brain."""
        if hasattr(mbrain_state, "execution"):
            # Add recent tool executions
            if mbrain_state.execution.tools_executed:
                recent_tools = mbrain_state.execution.tools_executed[-5:]
                tool_text = "## Recent Tool Executions\n"
                for tool in recent_tools:
                    tool_text += f"- {tool['tool_name']}: "
                    tool_result = tool.get("result", {})
                    if isinstance(tool_result, dict) and tool_result.get("success"):
                        tool_text += "Success"
                        # Add duration if available
                        duration = tool_result.get("duration_ms")
                        if duration is not None:
                            tool_text += f" ({duration:.0f}ms)"
                        tool_text += "\n"
                    else:
                        error = (
                            tool_result.get("error", "Unknown error")
                            if isinstance(tool_result, dict)
                            else "Unknown error"
                        )
                        tool_text += f"Failed - {error}\n"

                self._add_memory_item(
                    curated,
                    tool_text,
                    MemoryPriority.IMPORTANT,
                    "execution_history",
                    budget,
                )

    def _add_tool_context(
        self,
        curated: CuratedMemory,
        static_memory: StaticMemory,
        budget: MemoryBudget,
    ) -> None:
        """Add tool context for execution."""
        # Get available tools from static memory
        available_tools = static_memory.get("available_tools", {})
        if not available_tools or not isinstance(available_tools, dict):
            return
        # Build tool descriptions
        tool_lines = ["## Available Tools"]
        for tool_name, tool_info in available_tools.items():
            if isinstance(tool_info, dict):
                description = tool_info.get("description", "No description available")
                tool_lines.append(f"- **{tool_name}**: {description}")

                # Add parameter info if available
                params_schema = tool_info.get("parameters_schema", {})
                if params_schema and "properties" in params_schema:
                    required = params_schema.get("required", [])
                    param_info = []
                    for param, schema in params_schema["properties"].items():
                        param_desc = schema.get("description", "")
                        is_required = " (required)" if param in required else ""
                        param_info.append(f"  - {param}{is_required}: {param_desc}")
                    if param_info:
                        tool_lines.extend(param_info[:3])  # Limit to first 3 params
                        if len(param_info) > 3:
                            tool_lines.append(
                                f"  - ... and {len(param_info) - 3} more parameters"
                            )

        # Add the tool context as supplemental information
        if len(tool_lines) > 1:  # More than just the header
            tool_text = "\n".join(tool_lines)
            self._add_memory_item(
                curated,
                tool_text,
                MemoryPriority.SUPPLEMENTAL,
                "tool_context",
                budget,
            )

    def _add_historical_context(
        self, curated: CuratedMemory, context: str, budget: MemoryBudget
    ) -> None:
        """Add relevant historical context if space permits."""
        # Check if we have hierarchical memory
        if not self.hierarchical_memory:
            return

        # Get relevant features from state memory
        working_features = self.hierarchical_memory.state.get_working_features()
        if working_features:
            feature_text = "## Available Features\n"
            for feature_name in working_features[:5]:  # Limit to 5
                feature = self.hierarchical_memory.state.features[feature_name]
                feature_text += f"- **{feature_name}**: {feature.summary}\n"

            self._add_memory_item(
                curated,
                feature_text,
                MemoryPriority.SUPPLEMENTAL,
                "state_memory",
                budget,
            )

    def _add_notepad_context(
        self,
        curated: CuratedMemory,
        mbrain_state: Any,
        brain_role: str,
        budget: MemoryBudget,
    ) -> None:
        """Add relevant notepad entries to memory.

        Args:
            curated: The curated memory to add to
            mbrain_state: The M-brain state with notepad
            brain_role: Current brain role (for filtering)
            budget: Memory budget
        """
        if not hasattr(mbrain_state, "notepad"):
            return

        # Get recent notepad entries
        # Prioritize unread notes from other brains
        other_brain_notes = mbrain_state.notepad.search(
            author_brain=None, limit=10  # All authors
        )

        # Filter to notes from other brains or with relevant tags
        relevant_notes = []
        for note in other_brain_notes:
            # Include notes from other brains
            if note.author_brain != brain_role:
                relevant_notes.append(note)
            # Or notes tagged for this brain
            elif brain_role in note.tags:
                relevant_notes.append(note)
            # Or notes about current tasks
            elif any(
                tag in ["task_update", "knowledge_gap", "question"] for tag in note.tags
            ):
                relevant_notes.append(note)

        if relevant_notes:
            # Format notepad content
            notepad_text = "## Shared Notepad\n"
            for note in relevant_notes[:5]:  # Limit to 5 most recent
                notepad_text += f"\n[{note.author_brain}] "
                if note.tags:
                    notepad_text += f"[{', '.join(note.tags)}] "
                notepad_text += f"\n{note.content}\n"

            # Add as important (not critical) to allow other content priority
            self._add_memory_item(
                curated,
                notepad_text,
                MemoryPriority.IMPORTANT,
                "notepad",
                budget,
                relevance=0.8,  # Slightly lower relevance than direct context
            )

    def _generate_synopsis(self, items: list[MemoryItem]) -> str:
        """Generate a synopsis of memory items."""
        # Group items by priority and source
        by_priority: dict[MemoryPriority, list[MemoryItem]] = {}
        by_source: dict[str, list[MemoryItem]] = {}

        for item in items:
            # Group by priority
            if item.priority not in by_priority:
                by_priority[item.priority] = []
            by_priority[item.priority].append(item)

            # Group by source
            if item.source not in by_source:
                by_source[item.source] = []
            by_source[item.source].append(item)

        # Build synopsis focusing on critical and important items
        synopsis_parts = []

        # Add critical items summary
        if MemoryPriority.CRITICAL in by_priority:
            critical_items = by_priority[MemoryPriority.CRITICAL]
            synopsis_parts.append(f"Critical: {len(critical_items)} items")
            for item in critical_items[:2]:  # Show first 2
                preview = item.content[:100].replace("\n", " ")
                synopsis_parts.append(f"  - {preview}...")

        # Add important items summary
        if MemoryPriority.IMPORTANT in by_priority:
            important_items = by_priority[MemoryPriority.IMPORTANT]
            synopsis_parts.append(
                f"Important: {len(important_items)} items from "
                + ", ".join({item.source for item in important_items})
            )

        # Add source distribution
        source_summary = ", ".join(
            f"{source}: {len(items)}" for source, items in by_source.items()
        )
        synopsis_parts.append(f"Sources: {source_summary}")

        # Add token summary
        synopsis_parts.append(
            f"Total tokens: {sum(item.token_count for item in items)}"
        )

        return "\n".join(synopsis_parts)


class HierarchicalMemoryIntegration:
    """Integrates hierarchical memory system with M-brain architecture."""

    def __init__(self, hierarchical_memory: HierarchicalMemory | None = None) -> None:
        """Initialize with optional existing hierarchical memory."""
        self.memory = hierarchical_memory or HierarchicalMemory()
        self.token_counter = MemoryTokenCounter()

    def sync_with_mbrain_state(self, mbrain_state: Any) -> None:
        """Sync hierarchical memory with current M-brain state."""
        # Update working memory from M-brain state
        if hasattr(mbrain_state, "task_list"):
            # Create a summary of current tasks
            task_summary = mbrain_state.task_list.to_context_string()
            self.memory.working.set_task(task_summary)

        # Sync knowledge exploration
        if hasattr(mbrain_state, "knowledge"):
            for pack_id in mbrain_state.knowledge.expanded_packs:
                self.memory.working.add_explored_knowledge(
                    pack_id=pack_id,
                    relevance=1.0,
                    summary=f"Expanded knowledge pack: {pack_id}",
                )

        # Sync tool executions
        if hasattr(mbrain_state, "execution"):
            for tool_exec in mbrain_state.execution.tools_executed:
                tool_result = tool_exec.get("result", {})
                success = False
                error = None
                result_data = None

                if isinstance(tool_result, dict):
                    success = tool_result.get("success", False)
                    error = tool_result.get("error")
                    result_data = tool_result.get("result")

                self.memory.working.add_tool_result(
                    tool_name=tool_exec["tool_name"],
                    arguments=tool_exec.get("arguments", {}),
                    result=result_data,
                    success=success,
                    error=error,
                )

    def extract_historical_context(
        self, context: str, limit: int = 5
    ) -> list[MemoryItem]:
        """Extract relevant historical context as memory items."""
        items = []

        # Get relevant features
        working_features = self.memory.state.get_working_features()
        if working_features:
            feature_lines = []
            for feature_name in working_features[:limit]:
                feature = self.memory.state.features[feature_name]
                feature_lines.append(f"- **{feature_name}**: {feature.summary}")
                if feature.usage:
                    feature_lines.append(f"  Usage: {feature.usage}")

            if feature_lines:
                content = "## Available Features\n" + "\n".join(feature_lines)
                items.append(
                    MemoryItem(
                        content=content,
                        priority=MemoryPriority.SUPPLEMENTAL,
                        source="state_memory",
                        token_count=self.token_counter.count_tokens(content),
                        metadata={"type": "features"},
                    )
                )

        # Get recent events related to context
        recent_events = self.memory.events.get_recent_events(limit=limit)
        if recent_events:
            event_lines = ["## Recent History"]
            for event in recent_events:
                event_lines.append(
                    f"- {event.summary} ({event.timestamp.strftime('%Y-%m-%d %H:%M')})"
                )

            content = "\n".join(event_lines)
            items.append(
                MemoryItem(
                    content=content,
                    priority=MemoryPriority.ARCHIVAL,
                    source="event_log",
                    token_count=self.token_counter.count_tokens(content),
                    metadata={"type": "history"},
                )
            )

        return items

    def log_brain_execution(
        self,
        brain_name: str,
        task: str,
        result: Any,
        success: bool = True,
        artifacts: list[str] | None = None,
    ) -> str:
        """Log a brain execution event."""
        details = {
            "brain": brain_name,
            "task": task,
            "success": success,
            "result_summary": str(result),  # No truncation for DSPy errors
        }

        if success:
            return self.memory.events.log_task_completed(
                task=f"{brain_name}: {task}",
                results=details,
                artifacts=artifacts,
            )
        else:
            return self.memory.events.log_event(
                event_type=EventType.TASK_FAILED,
                summary=f"{brain_name} failed: {task}",
                details=details,
                artifacts=artifacts,
                errors=[str(result)],
            )

    def update_feature_from_execution(
        self,
        feature_name: str,
        status: FeatureStatus | str,
        summary: str | None = None,
        usage: str | None = None,
        brain_name: str | None = None,
    ) -> None:
        """Update a feature based on brain execution results."""
        self.memory.state.update_feature(
            name=feature_name,
            status=status,
            summary=summary,
            usage=usage,
        )

        # Log the update
        self.memory.events.log_event(
            event_type=EventType.FEATURE_MODIFIED,
            summary=f"Feature '{feature_name}' updated by {brain_name or 'system'}",
            details={
                "feature": feature_name,
                "new_status": str(status),
                "brain": brain_name,
            },
        )

    def create_brain_context(
        self, brain_name: str, include_history: bool = True
    ) -> list[dict[str, Any]]:
        """Create LLM context for a specific brain."""
        return self.memory.to_llm_context(
            focus=brain_name,
            include_history=include_history,
        )
