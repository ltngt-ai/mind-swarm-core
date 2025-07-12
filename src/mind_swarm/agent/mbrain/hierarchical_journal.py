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
    project_id: str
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
            "project_id": self.project_id,
            "agent_email": self.agent_email,
            "agent_type": self.agent_type,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "brain_config": self.brain_config,
            "tool_sets": self.tool_sets,
            "knowledge_packs": self.knowledge_packs,
            "executions": [e.to_dict(execution_detail) for e in self.executions],
            "transitions": [t.to_dict() for t in self.transitions],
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
        project_id: str,
        agent_id: str,
        agent_email: str = "",
        agent_type: str = "",
        journal_dir: Path | None = None,
    ):
        """Initialize the journal."""
        self.session = AgentSession(
            agent_id=agent_id,
            project_id=project_id,
            agent_email=agent_email,
            agent_type=agent_type,
        )

        # Set journal directory
        if journal_dir:
            self.journal_dir = journal_dir
        else:
            self.journal_dir = Path.home() / ".mind-swarm" / "journals"
        self.journal_dir.mkdir(parents=True, exist_ok=True)

        # Create journal file
        self.session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.journal_file = (
            self.journal_dir / f"{project_id}_{agent_id}_{self.session_id}.journal"
        )

        # Track current execution stack for nested modules
        self._execution_stack: list[ModuleExecution] = []
        self._execution_start_times: dict[str, float] = {}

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

    def start_module_execution(
        self, module_name: str, brain_name: str, inputs: dict[str, Any]
    ) -> str:
        """Start tracking a module execution."""
        execution = ModuleExecution(
            module_name=module_name, brain_name=brain_name, inputs=inputs
        )

        # Generate execution ID
        exec_id = f"{brain_name}_{module_name}_{time.time()}"
        self._execution_start_times[exec_id] = time.time()

        # Add to current stack or root
        if self._execution_stack:
            self._execution_stack[-1].sub_executions.append(execution)
        else:
            self.session.executions.append(execution)

        self._execution_stack.append(execution)
        return exec_id

    def end_module_execution(
        self,
        exec_id: str,
        outputs: dict[str, Any],
        reasoning_summary: str = "",
        success: bool = True,
    ) -> None:
        """End tracking a module execution."""
        if not self._execution_stack:
            logger.warning(f"No execution to end for {exec_id}")
            return

        execution = self._execution_stack.pop()

        # Calculate duration
        if exec_id in self._execution_start_times:
            duration_ms = int(
                (time.time() - self._execution_start_times[exec_id]) * 1000
            )
            execution.duration_ms = duration_ms
            del self._execution_start_times[exec_id]

        # Set outputs and summary
        execution.outputs = outputs
        execution.reasoning_summary = reasoning_summary
        execution.success = success

        # Update session stats
        self.session.total_llm_calls += len(execution.llm_calls)
        self.session.total_tool_calls += len(execution.tools_called)

        # Write to file
        self._save_current_state()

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
        exec_id: str,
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
        exec_id: str,
        model: str,
        prompt: str,
        response: str,
        tokens: dict[str, int] | None = None,
        temperature: float = 0.0,
        duration_ms: int | None = None,
    ) -> None:
        """Add LLM call to execution by ID."""
        # Find the execution by ID - could be on stack or already closed
        execution = None

        # First check current stack
        if self._execution_stack:
            execution = self._execution_stack[-1]

        # If not on stack, search all executions (including nested ones)
        if not execution:
            execution = self._find_execution_by_id(exec_id)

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

            # Save state since LLM calls might be added after module execution ends
            self._save_current_state()
        else:
            logger.warning(f"Could not find execution {exec_id} to add LLM call")

    def add_tool_execution(
        self,
        exec_id: str,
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

    def add_brain_transition(
        self, from_brain: str, to_brain: str, reason: str = ""
    ) -> None:
        """Add brain transition."""
        transition = BrainTransition(
            from_brain=from_brain, to_brain=to_brain, reason=reason
        )
        self.session.transitions.append(transition)
        self._save_current_state()

    def _save_current_state(self) -> None:
        """Save current journal state to file."""
        try:
            # Write full journal with all details - let the viewer decide what to show
            with open(self.journal_file, "w") as f:
                json.dump(self.session.to_dict(DetailLevel.RAW), f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save journal: {e}")

    def close(self) -> None:
        """Close the journal and save final state."""
        self.session.end_time = datetime.now()
        self._save_current_state()

        # Also save a summary file
        summary_file = self.journal_file.with_suffix(".summary.json")
        try:
            with open(summary_file, "w") as f:
                json.dump(self.session.to_dict(DetailLevel.SUMMARY), f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save journal summary: {e}")
