"""Hierarchical journal for M-brain agents with progressive detail levels.

This journal captures module executions as hierarchical entries that can be
progressively expanded to show more detail.
"""

import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum
from pathlib import Path
from typing import Any

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class DetailLevel(IntEnum):
    """Levels of detail for journal entries."""

    SUMMARY = 1  # Just module name and brain
    OVERVIEW = 2  # Inputs/outputs, truncated reasoning
    DETAILED = 3  # Full memory states, prompts
    RAW = 4  # Exact API calls


@dataclass
class ModuleExecution:
    """Represents a complete module execution with hierarchical detail."""

    # High-level summary
    module_name: str
    brain_name: str
    timestamp: datetime = field(default_factory=datetime.now)
    duration_ms: int | None = None
    success: bool = True

    # Overview level - inputs/outputs
    inputs: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    reasoning_summary: str = ""  # Truncated reasoning

    # Detailed level - memory and context
    memory_before: dict[str, Any] | None = None  # Memory state before
    memory_after: dict[str, Any] | None = None  # Memory state after
    knowledge_used: list[str] = field(default_factory=list)  # Knowledge pack IDs
    tools_called: list[dict[str, Any]] = field(default_factory=list)  # Tool executions

    # Raw level - exact LLM calls
    llm_calls: list[dict[str, Any]] = field(
        default_factory=list
    )  # Full prompts/responses

    # Nested executions (for complex modules)
    sub_executions: list["ModuleExecution"] = field(default_factory=list)

    def to_dict(self, level: DetailLevel = DetailLevel.SUMMARY) -> dict[str, Any]:
        """Convert to dict with specified detail level."""
        result: dict[str, Any] = {
            "module_name": self.module_name,
            "brain_name": self.brain_name,
            "timestamp": self.timestamp.isoformat(),
            "duration_ms": self.duration_ms,
            "success": self.success,
        }

        if level >= DetailLevel.OVERVIEW:
            result.update(
                {
                    "inputs": self._truncate_dict(self.inputs),
                    "outputs": self._truncate_dict(self.outputs),
                    "reasoning_summary": self.reasoning_summary[:500] + "..."
                    if len(self.reasoning_summary) > 500
                    else self.reasoning_summary,
                }
            )

        if level >= DetailLevel.DETAILED:
            result.update(
                {
                    "memory_before": self._summarize_memory(self.memory_before),
                    "memory_after": self._summarize_memory(self.memory_after),
                    "knowledge_used": self.knowledge_used,
                    "tools_called": [
                        self._summarize_tool(t) for t in self.tools_called
                    ],
                    "llm_calls": self.llm_calls,  # Include LLM calls at DETAILED level
                }
            )

        if level == DetailLevel.RAW:
            result.update(
                {
                    "memory_before_full": self.memory_before,
                    "memory_after_full": self.memory_after,
                    "tools_called_full": self.tools_called,
                    "llm_calls": self.llm_calls,
                }
            )

        if self.sub_executions:
            result["sub_executions"] = [e.to_dict(level) for e in self.sub_executions]

        return result

    def _truncate_dict(
        self, d: dict[str, Any], max_length: int = 200
    ) -> dict[str, Any]:
        """Truncate dictionary values for overview."""
        result = {}
        for k, v in d.items():
            if isinstance(v, str) and len(v) > max_length:
                result[k] = v[:max_length] + "..."
            elif isinstance(v, (list, dict)) and len(str(v)) > max_length:
                result[k] = f"<{type(v).__name__} with {len(v)} items>"
            else:
                result[k] = v
        return result

    def _summarize_memory(self, memory: dict[str, Any] | None) -> dict[str, Any] | None:
        """Summarize memory state."""
        if not memory:
            return None

        return {
            "total_tokens": memory.get("total_tokens", 0),
            "entry_count": len(memory.get("entries", [])),
            "types": list(
                {e.get("type", "unknown") for e in memory.get("entries", [])}
            ),
        }

    def _summarize_tool(self, tool: dict[str, Any]) -> dict[str, Any]:
        """Summarize tool execution."""
        return {
            "name": tool.get("name", "unknown"),
            "success": tool.get("success", True),
            "duration_ms": tool.get("duration_ms"),
        }


@dataclass
class StateChangeEntry:
    """Records state changes as timeline entries."""

    brain_name: str
    state_type: str
    change_description: str
    old_value: Any = None
    new_value: Any = None
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_type": "state_change",
            "brain_name": self.brain_name,
            "state_type": self.state_type,
            "change_description": self.change_description,
            "old_value": self.old_value,
            "new_value": self.new_value,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class BrainDecisionEntry:
    """Records brain decisions as timeline entries."""

    brain_name: str
    decision: str
    next_brain: str | None = None
    reasoning: str = ""
    context: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_type": "brain_decision",
            "brain_name": self.brain_name,
            "decision": self.decision,
            "next_brain": self.next_brain,
            "reasoning": self.reasoning,
            "context": self.context,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class BrainTransition:
    """Represents a transition between brains."""

    from_brain: str
    to_brain: str
    reason: str
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "from_brain": self.from_brain,
            "to_brain": self.to_brain,
            "reason": self.reason,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class AgentSession:
    """Represents an entire agent session."""

    agent_id: str
    subspace_name: str
    agent_email: str
    agent_type: str
    start_time: datetime = field(default_factory=datetime.now)
    end_time: datetime | None = None

    # Session configuration
    brain_config: list[dict[str, Any]] = field(default_factory=list)
    tool_sets: list[str] = field(default_factory=list)
    knowledge_packs: list[str] = field(default_factory=list)

    # Execution flow
    executions: list[ModuleExecution] = field(default_factory=list)
    transitions: list[BrainTransition] = field(default_factory=list)
    state_changes: list[StateChangeEntry] = field(default_factory=list)
    brain_decisions: list[BrainDecisionEntry] = field(default_factory=list)

    # Summary statistics
    total_llm_calls: int = 0
    total_tokens: int = 0
    total_tool_calls: int = 0

    def to_dict(
        self, execution_detail: DetailLevel = DetailLevel.SUMMARY
    ) -> dict[str, Any]:
        """Convert to dict with specified detail level for executions."""
        return {
            "agent_id": self.agent_id,
            "subspace_name": self.subspace_name,
            "agent_email": self.agent_email,
            "agent_type": self.agent_type,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "brain_config": self.brain_config,
            "tool_sets": self.tool_sets,
            "knowledge_packs": self.knowledge_packs,
            "executions": [e.to_dict(execution_detail) for e in self.executions],
            "transitions": [t.to_dict() for t in self.transitions],
            "state_changes": [s.to_dict() for s in self.state_changes],
            "brain_decisions": [b.to_dict() for b in self.brain_decisions],
            "summary": {
                "total_executions": len(self.executions),
                "total_transitions": len(self.transitions),
                "total_llm_calls": self.total_llm_calls,
                "total_tokens": self.total_tokens,
                "total_tool_calls": self.total_tool_calls,
            },
        }


class HierarchicalJournal:
    """Journal that captures hierarchical execution data."""

    def __init__(
        self,
        subspace_name: str,
        agent_id: str,
        agent_email: str = "",
        agent_type: str = "",
        journal_dir: Path | None = None,
        agent_home_path: str | None = None,
    ):
        """Initialize the journal."""
        self.session = AgentSession(
            agent_id=agent_id,
            subspace_name=subspace_name,
            agent_email=agent_email,
            agent_type=agent_type,
        )

        # Set journal directory using PathManager for consistent path resolution
        if journal_dir:
            self.journal_dir = journal_dir
        elif agent_home_path:
            # Use agent home directory for persistent storage
            self.journal_dir = Path(agent_home_path) / "journals"
        else:
            # Fallback to system journals directory via PathManager
            try:
                from mind_swarm.services.path_manager import get_path_manager

                path_manager = get_path_manager()
                self.journal_dir = path_manager.get_system_fallback_journals_path()
            except Exception:
                # Ultimate fallback if PathManager not available
                self.journal_dir = Path.home() / ".mind-swarm" / "journals"
        self.journal_dir.mkdir(parents=True, exist_ok=True)

        # Create journal file
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[
            :-3
        ]  # Include milliseconds
        self.journal_file = (
            self.journal_dir / f"{subspace_name}_{agent_id}_{self.session_id}.journal"
        )

        # Track current execution stack for nested modules
        self._execution_stack: list[ModuleExecution] = []

        # Track last save time for periodic saves
        self._last_save_time = time.monotonic()
        self._save_interval = 30.0  # Save every 30 seconds during active execution

        logger.info(f"Hierarchical journal initialized: {self.journal_file}")

    def set_configuration(
        self,
        brain_config: list[dict[str, Any]] | None = None,
        tool_sets: list[str] | None = None,
        knowledge_packs: list[str] | None = None,
    ) -> None:
        """Set session configuration."""
        if brain_config:
            self.session.brain_config = brain_config
        if tool_sets:
            self.session.tool_sets = tool_sets
        if knowledge_packs:
            self.session.knowledge_packs = knowledge_packs

    def push_module(
        self, module_name: str, brain_name: str, inputs: dict[str, Any]
    ) -> None:
        """Push a new module execution onto the stack."""
        execution = ModuleExecution(
            module_name=module_name, brain_name=brain_name, inputs=inputs
        )

        # Add to current stack or root
        if self._execution_stack:
            self._execution_stack[-1].sub_executions.append(execution)
        else:
            self.session.executions.append(execution)

        self._execution_stack.append(execution)

        # Log to narrative
        depth = len(self._execution_stack)
        indent = "  " * (depth - 1)
        logger.info(f"{indent}→ Entering {module_name} (brain: {brain_name})")

    def pop_module(
        self,
        outputs: dict[str, Any] | None = None,
        success: bool = True,
    ) -> None:
        """Pop the current module execution from the stack."""
        if not self._execution_stack:
            logger.warning("No module to pop from stack")
            return

        execution = self._execution_stack.pop()
        end_time = datetime.now()
        execution.outputs = outputs or {}
        execution.success = success

        # Calculate duration using timestamp as start time
        execution.duration_ms = int(
            (end_time - execution.timestamp).total_seconds() * 1000
        )

        # Log to narrative
        depth = len(self._execution_stack)
        indent = "  " * depth
        status = "✓" if success else "✗"
        logger.info(f"{indent}← {status} Exiting {execution.module_name}")

        # Update session stats
        self.session.total_llm_calls += len(execution.llm_calls)
        self.session.total_tool_calls += len(execution.tools_called)

        # Write to file - force save when module completes
        self._save_current_state(force=True)

    def _find_execution_by_id(self, exec_id: str) -> ModuleExecution | None:
        """Find an execution by ID in all sessions (including nested ones)."""

        def search_executions(
            executions: list[ModuleExecution],
        ) -> ModuleExecution | None:
            for execution in executions:
                # Check if this execution matches the ID pattern
                if exec_id.startswith(
                    f"{execution.brain_name}_{execution.module_name}_"
                ):
                    return execution
                # Search nested executions
                found = search_executions(execution.sub_executions)
                if found:
                    return found
            return None

        return search_executions(self.session.executions)

    def add_memory_snapshot(
        self,
        memory_before: dict[str, Any] | None = None,
        memory_after: dict[str, Any] | None = None,
    ) -> None:
        """Add memory snapshot to current execution."""
        if self._execution_stack:
            execution = self._execution_stack[-1]
            if memory_before:
                execution.memory_before = memory_before
            if memory_after:
                execution.memory_after = memory_after

    def add_llm_call(
        self,
        model: str,
        prompt: str,
        response: str,
        tokens: dict[str, int] | None = None,
        temperature: float = 0.0,
        duration_ms: int | None = None,
    ) -> None:
        """Add LLM call to the current module on the stack."""
        if not self._execution_stack:
            logger.warning("No module on stack to add LLM call to")
            return

        # Add to the current execution on top of stack
        execution = self._execution_stack[-1]

        if execution:
            llm_call = {
                "model": model,
                "prompt": prompt,
                "response": response,
                "temperature": temperature,
                "tokens": tokens or {},
                "duration_ms": duration_ms,
                "timestamp": datetime.now().isoformat(),
            }
            execution.llm_calls.append(llm_call)

            # Update token count
            if tokens:
                self.session.total_tokens += tokens.get("total", 0)

            # Don't save here - wait until module completes or a safe checkpoint
            # self._save_current_state()

    def add_tool_execution(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        result: Any,
        success: bool = True,
        duration_ms: int | None = None,
    ) -> None:
        """Add tool execution to current execution."""
        if self._execution_stack:
            execution = self._execution_stack[-1]
            tool_exec = {
                "name": tool_name,
                "arguments": arguments,
                "result": result,
                "success": success,
                "duration_ms": duration_ms,
                "timestamp": datetime.now().isoformat(),
            }
            execution.tools_called.append(tool_exec)

            # Check if we need to do a periodic save after tool execution
            # This is a safe checkpoint since the tool has completed
            self._check_periodic_save()

    def add_brain_transition(
        self, from_brain: str, to_brain: str, reason: str = ""
    ) -> None:
        """Add brain transition."""
        transition = BrainTransition(
            from_brain=from_brain, to_brain=to_brain, reason=reason
        )
        self.session.transitions.append(transition)
        # Force save on brain transitions - major state change
        self._save_current_state(force=True)

    def _save_current_state(self, force: bool = False) -> None:
        """Save current journal state to file.

        Args:
            force: If True, always save. Otherwise, only save at safe checkpoints.
        """
        # Only save at safe checkpoints unless forced:
        # 1. When a module execution completes (pop_module)
        # 2. When a brain transition occurs (major state change)
        # 3. When the session ends (close)
        # 4. When explicitly forced

        # Don't save in the middle of active executions unless forced
        if not force and self._execution_stack:
            # We're in the middle of an execution - don't save yet
            return

        try:
            # Write full journal with all details - let the viewer decide what to show
            with open(self.journal_file, "w") as f:
                json.dump(self.session.to_dict(DetailLevel.RAW), f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save journal: {e}")

        # Update last save time
        self._last_save_time = time.monotonic()

    def _check_periodic_save(self) -> None:
        """Check if we should do a periodic save during long executions.

        Only saves at safe checkpoints (after tool execution) to avoid
        incomplete journal entries.
        """
        current_time = time.monotonic()
        if current_time - self._last_save_time > self._save_interval:
            # We're at a safe checkpoint (just completed a tool execution)
            # so we can save even though we're in the middle of executions
            logger.info(f"Performing periodic save after {self._save_interval}s")
            self._save_current_state(force=True)

    def state_changed(
        self,
        brain_name: str,
        state_type: str,
        change_description: str,
        old_value: Any = None,
        new_value: Any = None,
    ) -> None:
        """Record a state change."""
        # Add as session-level entry for timeline visibility
        entry = StateChangeEntry(
            brain_name=brain_name,
            state_type=state_type,
            change_description=change_description,
            old_value=old_value,
            new_value=new_value,
        )
        self.session.state_changes.append(entry)
        # Don't save for minor state changes - wait for execution completion
        # self._save_current_state()

        # Also add as tool execution if in module context
        if self._execution_stack:
            self.add_tool_execution(
                tool_name="state_change",
                arguments={
                    "state_type": state_type,
                    "change_description": change_description,
                    "old_value": old_value,
                    "new_value": new_value,
                },
                result=f"State {state_type} changed: {change_description}",
                success=True,
            )

    def brain_decision(
        self,
        brain_name: str,
        decision: str,
        next_brain: str | None = None,
        reasoning: str = "",
        context: dict[str, Any] | None = None,
    ) -> None:
        """Record a brain decision."""
        # Add as session-level entry for timeline visibility
        entry = BrainDecisionEntry(
            brain_name=brain_name,
            decision=decision,
            next_brain=next_brain,
            reasoning=reasoning,
            context=context or {},
        )
        self.session.brain_decisions.append(entry)
        # Don't save for decisions - wait for execution completion
        # self._save_current_state()

        # Also add as tool execution if in module context
        if self._execution_stack:
            self.add_tool_execution(
                tool_name="brain_decision",
                arguments={
                    "decision": decision,
                    "next_brain": next_brain,
                    "reasoning": reasoning,
                    "context": context or {},
                },
                result=f"Decision: {decision}",
                success=True,
            )

    def save_summary(self) -> None:
        """Save execution summary to a separate file."""
        summary_file = self.journal_file.with_suffix(".summary.json")
        try:
            with open(summary_file, "w") as f:
                json.dump(self.session.to_dict(DetailLevel.SUMMARY), f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save journal summary: {e}")

    def close(self) -> None:
        """Close the journal and save final state."""
        self.session.end_time = datetime.now()
        # Force save when closing
        self._save_current_state(force=True)
        self.save_summary()
