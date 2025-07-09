"""
Hierarchical Memory System for Mind-Swarm Agents

A memory system that separates current state from history, providing efficient
access to what agents need to know without the noise of how they learned it.

This is designed for long-running agents that need to:
- Know the current state of features and capabilities
- Reference historical events when needed
- Maintain clean working memory for each task
- Access indexed knowledge efficiently
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class EventType(str, Enum):
    """Types of events that can be logged."""

    FEATURE_BUILT = "feature_built"
    FEATURE_MODIFIED = "feature_modified"
    BUG_FIXED = "bug_fixed"
    TASK_COMPLETED = "task_completed"
    TASK_FAILED = "task_failed"
    DECISION_MADE = "decision_made"
    ERROR_ENCOUNTERED = "error_encountered"
    KNOWLEDGE_ACQUIRED = "knowledge_acquired"
    TOOL_EXECUTED = "tool_executed"
    STATE_CHANGED = "state_changed"


class FeatureStatus(str, Enum):
    """Status of a feature in the system."""

    WORKING = "working"
    IN_PROGRESS = "in_progress"
    BROKEN = "broken"
    DEPRECATED = "deprecated"
    PLANNED = "planned"


@dataclass
class HistoryRef:
    """Reference to a historical event."""

    event_id: str
    timestamp: datetime
    event_type: EventType
    summary: str


@dataclass
class FeatureState:
    """Current state of a feature."""

    name: str
    status: FeatureStatus
    summary: str  # What this feature does
    usage: str  # How to use this feature
    api_reference: str | None = None  # Quick API/interface reference
    dependencies: list[str] = field(
        default_factory=list
    )  # Other features this depends on
    history_refs: list[HistoryRef] = field(
        default_factory=list
    )  # Links to relevant history
    last_modified: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Capability:
    """A capability the agent has."""

    name: str
    description: str
    category: str  # e.g., "communication", "file_management", "analysis"
    tools_required: list[str] = field(default_factory=list)
    knowledge_required: list[str] = field(default_factory=list)
    enabled: bool = True


@dataclass
class Decision:
    """A decision made during task execution."""

    decision: str
    rationale: str
    alternatives_considered: list[str] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class ToolResult:
    """Result from a tool execution."""

    tool_name: str
    arguments: dict[str, Any]
    result: Any
    success: bool
    error: str | None = None
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class KnowledgeRef:
    """Reference to explored knowledge."""

    pack_id: str
    section_id: str | None = None
    relevance: float = 1.0  # 0-1 relevance score
    summary: str | None = None


@dataclass
class StateMemory:
    """Current state of the world - the 'truth' about what exists."""

    features: dict[str, FeatureState] = field(default_factory=dict)
    capabilities: dict[str, Capability] = field(default_factory=dict)
    relationships: dict[str, list[str]] = field(
        default_factory=dict
    )  # feature -> dependent features
    global_state: dict[str, Any] = field(
        default_factory=dict
    )  # General state variables

    def update_feature(
        self,
        name: str,
        status: FeatureStatus | str | None = None,
        summary: str | None = None,
        usage: str | None = None,
        api_reference: str | None = None,
    ) -> None:
        """Update or create a feature state."""
        if name not in self.features:
            self.features[name] = FeatureState(
                name=name,
                status=FeatureStatus(status) if status else FeatureStatus.PLANNED,
                summary=summary or "",
                usage=usage or "",
            )
        else:
            feature = self.features[name]
            if status is not None:
                feature.status = FeatureStatus(status)
            if summary is not None:
                feature.summary = summary
            if usage is not None:
                feature.usage = usage
            if api_reference is not None:
                feature.api_reference = api_reference

        self.features[name].last_modified = datetime.now()

    def add_capability(self, name: str, description: str, category: str) -> None:
        """Add or update a capability."""
        self.capabilities[name] = Capability(
            name=name, description=description, category=category
        )

    def add_feature_relationship(self, feature: str, depends_on: str) -> None:
        """Add a dependency relationship between features."""
        if feature not in self.relationships:
            self.relationships[feature] = []
        if depends_on not in self.relationships[feature]:
            self.relationships[feature].append(depends_on)

    def get_feature_status(self, name: str) -> FeatureStatus | None:
        """Get the status of a feature."""
        feature = self.features.get(name)
        return feature.status if feature else None

    def get_working_features(self) -> list[str]:
        """Get all features that are currently working."""
        return [
            name
            for name, feature in self.features.items()
            if feature.status == FeatureStatus.WORKING
        ]


@dataclass
class WorkingMemory:
    """Active task context - cleared between tasks."""

    # Current task info
    current_task: str | None = None
    task_breakdown: list[str] = field(default_factory=list)
    decisions_made: list[Decision] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)
    iteration_state: dict[str, Any] = field(default_factory=dict)

    # Knowledge brain specific
    explored_knowledge: list[KnowledgeRef] = field(default_factory=list)
    curated_context: str | None = None
    knowledge_gaps: list[str] = field(default_factory=list)

    # Doer brain specific
    execution_plan: list[str] = field(default_factory=list)
    completed_steps: list[str] = field(default_factory=list)
    pending_steps: list[str] = field(default_factory=list)

    # Shared context
    relevant_features: list[str] = field(default_factory=list)
    error_context: list[str] = field(default_factory=list)

    def set_task(self, task: str) -> None:
        """Set the current task and clear previous task data."""
        self.clear()
        self.current_task = task

    def add_decision(
        self, decision: str, rationale: str, alternatives: list[str] | None = None
    ) -> None:
        """Record a decision made during task execution."""
        self.decisions_made.append(
            Decision(
                decision=decision,
                rationale=rationale,
                alternatives_considered=alternatives or [],
            )
        )

    def add_tool_result(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        result: Any,
        success: bool = True,
        error: str | None = None,
    ) -> None:
        """Record a tool execution result."""
        self.tool_results.append(
            ToolResult(
                tool_name=tool_name,
                arguments=arguments,
                result=result,
                success=success,
                error=error,
            )
        )

    def add_explored_knowledge(
        self,
        pack_id: str,
        section_id: str | None = None,
        relevance: float = 1.0,
        summary: str | None = None,
    ) -> None:
        """Record knowledge exploration."""
        self.explored_knowledge.append(
            KnowledgeRef(
                pack_id=pack_id,
                section_id=section_id,
                relevance=relevance,
                summary=summary,
            )
        )

    def clear(self) -> None:
        """Clear all working memory."""
        self.current_task = None
        self.task_breakdown.clear()
        self.decisions_made.clear()
        self.tool_results.clear()
        self.iteration_state.clear()
        self.explored_knowledge.clear()
        self.curated_context = None
        self.knowledge_gaps.clear()
        self.execution_plan.clear()
        self.completed_steps.clear()
        self.pending_steps.clear()
        self.relevant_features.clear()
        self.error_context.clear()


@dataclass
class Event:
    """An event in the system history."""

    event_id: str
    timestamp: datetime
    event_type: EventType
    summary: str
    details: dict[str, Any] = field(default_factory=dict)
    artifacts: list[str] = field(default_factory=list)  # Files created/modified
    errors: list[str] = field(default_factory=list)  # Errors encountered
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class EventLog:
    """Append-only log of what happened - can be summarized/pruned."""

    events: list[Event] = field(default_factory=list)
    _event_counter: int = field(default=0, init=False)

    def log_event(
        self,
        event_type: EventType,
        summary: str,
        details: dict[str, Any] | None = None,
        artifacts: list[str] | None = None,
        errors: list[str] | None = None,
    ) -> str:
        """Log an event and return its ID."""
        self._event_counter += 1
        event_id = (
            f"event_{self._event_counter}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        )

        event = Event(
            event_id=event_id,
            timestamp=datetime.now(),
            event_type=event_type,
            summary=summary,
            details=details or {},
            artifacts=artifacts or [],
            errors=errors or [],
        )

        self.events.append(event)
        return event_id

    def log_feature_built(
        self,
        feature_name: str,
        details: dict[str, Any],
        artifacts: list[str] | None = None,
    ) -> str:
        """Log that a feature was built."""
        return self.log_event(
            EventType.FEATURE_BUILT,
            f"Built feature: {feature_name}",
            details=details,
            artifacts=artifacts,
        )

    def log_task_completed(
        self, task: str, results: dict[str, Any], artifacts: list[str] | None = None
    ) -> str:
        """Log task completion."""
        return self.log_event(
            EventType.TASK_COMPLETED,
            f"Completed task: {task}",
            details=results,
            artifacts=artifacts,
        )

    def log_error(
        self,
        error_summary: str,
        error_details: str,
        context: dict[str, Any] | None = None,
    ) -> str:
        """Log an error."""
        return self.log_event(
            EventType.ERROR_ENCOUNTERED,
            error_summary,
            details=context or {},
            errors=[error_details],
        )

    def get_recent_events(
        self, limit: int = 10, event_type: EventType | None = None
    ) -> list[Event]:
        """Get recent events, optionally filtered by type."""
        filtered = self.events
        if event_type:
            filtered = [e for e in self.events if e.event_type == event_type]

        return filtered[-limit:]

    def get_events_for_feature(self, feature_name: str) -> list[Event]:
        """Get all events related to a specific feature."""
        related_events = []
        for event in self.events:
            # Check summary
            if feature_name.lower() in event.summary.lower():
                related_events.append(event)
                continue

            # Check artifacts
            for artifact in event.artifacts:
                if feature_name.lower() in artifact.lower():
                    related_events.append(event)
                    break

            # Check details
            if feature_name in str(event.details):
                related_events.append(event)

        return related_events


@dataclass
class Pattern:
    """A reusable pattern or solution."""

    name: str
    description: str
    when_to_use: str
    implementation: str
    examples: list[str] = field(default_factory=list)
    related_patterns: list[str] = field(default_factory=list)


@dataclass
class KnowledgeIndex:
    """Indexed knowledge for quick retrieval."""

    knowledge_packs: dict[str, Any] = field(
        default_factory=dict
    )  # pack_id -> pack content
    concept_map: dict[str, list[str]] = field(
        default_factory=dict
    )  # concept -> pack_ids
    usage_patterns: dict[str, Pattern] = field(default_factory=dict)
    search_cache: dict[str, list[KnowledgeRef]] = field(default_factory=dict)

    def index_concept(self, concept: str, pack_ids: list[str]) -> None:
        """Index a concept to knowledge packs."""
        if concept not in self.concept_map:
            self.concept_map[concept] = []
        for pack_id in pack_ids:
            if pack_id not in self.concept_map[concept]:
                self.concept_map[concept].append(pack_id)

    def add_pattern(self, pattern: Pattern) -> None:
        """Add a usage pattern."""
        self.usage_patterns[pattern.name] = pattern

    def search(self, query: str) -> list[KnowledgeRef]:
        """Search for relevant knowledge."""
        # Simple implementation - can be enhanced with better search
        if query in self.search_cache:
            return self.search_cache[query]

        results = []
        query_lower = query.lower()

        # Search concepts
        for concept, pack_ids in self.concept_map.items():
            if query_lower in concept.lower():
                for pack_id in pack_ids:
                    results.append(
                        KnowledgeRef(
                            pack_id=pack_id,
                            relevance=0.8,
                            summary=f"Related to concept: {concept}",
                        )
                    )

        # Cache results
        self.search_cache[query] = results
        return results

    def get_related(self, concept: str) -> list[str]:
        """Get knowledge packs related to a concept."""
        return self.concept_map.get(concept, [])


@dataclass
class HierarchicalMemory:
    """
    Hierarchical memory system that separates state, working memory, history, and knowledge.
    """

    state: StateMemory = field(default_factory=StateMemory)
    working: WorkingMemory = field(default_factory=WorkingMemory)
    events: EventLog = field(default_factory=EventLog)
    knowledge: KnowledgeIndex = field(default_factory=KnowledgeIndex)

    def to_llm_context(
        self, focus: str | None = None, include_history: bool = False
    ) -> list[dict[str, Any]]:
        """
        Convert relevant memory to LLM message format.

        Args:
            focus: Optional focus area to filter context
            include_history: Whether to include historical events

        Returns:
            List of messages in LLM format
        """
        messages = []

        # System message with current state summary
        state_summary = self._create_state_summary(focus)
        if state_summary:
            messages.append({"role": "system", "content": state_summary})

        # Add working memory context if active
        if self.working.current_task:
            working_summary = self._create_working_summary()
            messages.append(
                {
                    "role": "user",
                    "content": f"Current task: {self.working.current_task}\n\n{working_summary}",
                }
            )

        # Include recent relevant history if requested
        if include_history:
            history_summary = self._create_history_summary(focus)
            if history_summary:
                messages.append({"role": "assistant", "content": history_summary})

        return messages

    def _create_state_summary(self, focus: str | None) -> str:
        """Create a summary of current state."""
        parts = []

        # Add working features
        working_features = self.state.get_working_features()
        if working_features:
            parts.append("## Current Working Features")
            for feature_name in working_features:
                feature = self.state.features[feature_name]
                parts.append(f"- **{feature_name}**: {feature.summary}")
                if feature.usage:
                    parts.append(f"  Usage: {feature.usage}")

        # Add capabilities
        if self.state.capabilities:
            parts.append("\n## Available Capabilities")
            categories: dict[str, list[Capability]] = {}
            for cap in self.state.capabilities.values():
                if cap.enabled:
                    if cap.category not in categories:
                        categories[cap.category] = []
                    categories[cap.category].append(cap)

            for category, caps in categories.items():
                parts.append(f"\n### {category.title()}")
                for cap in caps:
                    parts.append(f"- **{cap.name}**: {cap.description}")

        return "\n".join(parts) if parts else ""

    def _create_working_summary(self) -> str:
        """Create a summary of working memory."""
        parts = []

        # Task breakdown
        if self.working.task_breakdown:
            parts.append("Task breakdown:")
            for step in self.working.task_breakdown:
                parts.append(f"- {step}")

        # Recent decisions
        if self.working.decisions_made:
            parts.append("\nRecent decisions:")
            for decision in self.working.decisions_made[-3:]:  # Last 3 decisions
                parts.append(f"- {decision.decision} (because: {decision.rationale})")

        # Curated context (for knowledge brain)
        if self.working.curated_context:
            parts.append(f"\nCurated context:\n{self.working.curated_context}")

        # Execution status (for doer brain)
        if self.working.completed_steps:
            parts.append(f"\nCompleted steps: {len(self.working.completed_steps)}")
            parts.append(f"Pending steps: {len(self.working.pending_steps)}")

        return "\n".join(parts)

    def _create_history_summary(self, focus: str | None) -> str:
        """Create a summary of relevant history."""
        recent_events = self.events.get_recent_events(limit=5)
        if not recent_events:
            return ""

        parts = ["## Recent History"]
        for event in recent_events:
            parts.append(
                f"- {event.summary} ({event.timestamp.strftime('%Y-%m-%d %H:%M')})"
            )

        return "\n".join(parts)

    def create_feature_reference(self, feature_name: str) -> HistoryRef | None:
        """Create a reference to the current state of a feature."""
        feature = self.state.features.get(feature_name)
        if not feature:
            return None

        # Find the most recent event for this feature
        feature_events = self.events.get_events_for_feature(feature_name)
        if feature_events:
            latest_event = feature_events[-1]
            return HistoryRef(
                event_id=latest_event.event_id,
                timestamp=latest_event.timestamp,
                event_type=latest_event.event_type,
                summary=f"Current state: {feature.status.value}",
            )
        return None
