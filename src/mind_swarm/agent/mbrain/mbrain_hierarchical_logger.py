"""M-Brain Hierarchical Logger that captures module executions as structured entries.

This logger maintains the narrative log for backwards compatibility while creating
hierarchical journal entries for module executions.
"""

import time
from typing import Any, Optional

from mind_swarm.agent.mbrain.hierarchical_journal import HierarchicalJournal
from mind_swarm.agent.mbrain.mbrain_narrative_logger_enhanced import (
    MBrainNarrativeLoggerEnhanced,
)
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class MBrainHierarchicalLogger:
    """Logger that captures hierarchical execution data."""

    def __init__(
        self,
        project_id: str,
        agent_id: str,
        agent_email: str = "",
        agent_type: str = "",
        logs_to: str = "mbrain_agents",
    ):
        """Initialize both loggers."""
        # Keep narrative logger for backwards compatibility
        self.narrative_logger = MBrainNarrativeLoggerEnhanced(
            agent_id=agent_id, project_id=project_id, logs_to=logs_to
        )

        # Create hierarchical journal
        self.journal = HierarchicalJournal(
            project_id=project_id,
            agent_id=agent_id,
            agent_email=agent_email,
            agent_type=agent_type,
        )

        # Track module execution context
        self._current_exec_id: Optional[str] = None
        self._module_start_time: Optional[float] = None

        # Buffer for collecting module data
        self._current_inputs: dict[str, Any] = {}
        self._current_memory_before: Optional[dict[str, Any]] = None
        self._reasoning_buffer: list[str] = []

    def set_session_metadata(
        self,
        brain_config: list[dict[str, Any]] = None,
        tool_sets: list[str] = None,
        knowledge_packs: list[str] = None,
    ):
        """Set session metadata."""
        self.journal.set_configuration(brain_config, tool_sets, knowledge_packs)

    # ========== Module Execution Tracking ==========

    def start_module(self, brain_name: str, module_name: str, inputs: dict[str, Any]):
        """Start tracking a DSPy module execution."""
        # Log to narrative
        self.narrative_logger.log_info(
            f"🧩 [{brain_name}] Starting module: {module_name}"
        )

        # Start hierarchical tracking
        self._current_exec_id = self.journal.start_module_execution(
            module_name=module_name, brain_name=brain_name, inputs=inputs
        )
        self._module_start_time = time.time()
        self._current_inputs = inputs
        self._reasoning_buffer = []

        return self._current_exec_id

    def end_module(self, outputs: dict[str, Any], success: bool = True):
        """End tracking a DSPy module execution."""
        if not self._current_exec_id:
            logger.warning("No module execution to end")
            return

        # Create reasoning summary from buffer
        reasoning_summary = "\n".join(self._reasoning_buffer[:5])  # First 5 lines
        if len(self._reasoning_buffer) > 5:
            reasoning_summary += f"\n... ({len(self._reasoning_buffer) - 5} more lines)"

        # Log to narrative
        self.narrative_logger.log_info("✅ Module completed")

        # End hierarchical tracking
        self.journal.end_module_execution(
            exec_id=self._current_exec_id,
            outputs=outputs,
            reasoning_summary=reasoning_summary,
            success=success,
        )

        self._current_exec_id = None
        self._module_start_time = None
        self._reasoning_buffer = []

    def add_module_reasoning(self, reasoning: str):
        """Add reasoning to current module execution."""
        if self._current_exec_id:
            self._reasoning_buffer.append(reasoning)

    # ========== Memory Tracking ==========

    def log_memory_before(
        self, brain_name: str, memory_type: str, memory_data: dict[str, Any]
    ):
        """Log memory state before module execution."""
        # Log summary to narrative
        total_tokens = memory_data.get("total_tokens", 0)
        entry_count = len(memory_data.get("entries", []))
        self.narrative_logger.log_info(
            f"💾 [{brain_name}] Memory ({memory_type}) before: {entry_count} entries, {total_tokens} tokens"
        )

        # Store for journal
        if self._current_exec_id:
            self._current_memory_before = memory_data

    def log_memory_after(
        self, brain_name: str, memory_type: str, memory_data: dict[str, Any]
    ):
        """Log memory state after module execution."""
        # Log summary to narrative
        total_tokens = memory_data.get("total_tokens", 0)
        entry_count = len(memory_data.get("entries", []))
        self.narrative_logger.log_info(
            f"💾 [{brain_name}] Memory ({memory_type}) after: {entry_count} entries, {total_tokens} tokens"
        )

        # Add to journal
        if self._current_exec_id:
            self.journal.add_memory_snapshot(
                exec_id=self._current_exec_id,
                memory_before=self._current_memory_before,
                memory_after=memory_data,
            )

    def log_memory_state(
        self, brain_name: str, memory_type: str, memory_data: dict[str, Any]
    ):
        """Log memory state (for compatibility)."""
        # This is called at various points, capture as appropriate
        if self._current_exec_id and not self._current_memory_before:
            self._current_memory_before = memory_data

        # Still log to narrative
        self.narrative_logger.log_memory_state(brain_name, memory_type, memory_data)

    # ========== LLM Calls ==========

    def log_llm_call(
        self,
        brain_name: str,
        model: str,
        module_name: str,
        prompt: str,
        response: str,
        temperature: float = 0.0,
        max_tokens: Optional[int] = None,
        tokens_used: Optional[dict[str, int]] = None,
        duration_ms: Optional[int] = None,
        error: Optional[str] = None,
    ):
        """Log LLM call."""
        # Log summary to narrative
        self.narrative_logger.log_llm_call(
            prompt=prompt,
            response=response,
            model=model,
            tokens_used=tokens_used,
            module_name=module_name,
        )

        # Add to current module execution
        if self._current_exec_id:
            self.journal.add_llm_call(
                exec_id=self._current_exec_id,
                model=model,
                prompt=prompt,
                response=response,
                tokens=tokens_used,
                temperature=temperature,
                duration_ms=duration_ms,
            )

        # Extract reasoning from response if available
        if response and not error:
            # Look for reasoning patterns in response
            lines = response.split("\n")
            for line in lines[:10]:  # First 10 lines
                if any(
                    keyword in line.lower()
                    for keyword in ["because", "therefore", "since", "reasoning"]
                ):
                    self.add_module_reasoning(line.strip())

    def add_llm_call(
        self,
        exec_id: str,
        model: str,
        prompt: str,
        response: str,
        tokens: Optional[dict[str, int]] = None,
        temperature: float = 0.0,
        duration_ms: Optional[int] = None,
    ):
        """Add LLM call to a specific execution (used by DSPy logging wrapper)."""
        self.journal.add_llm_call(
            exec_id=exec_id,
            model=model,
            prompt=prompt,
            response=response,
            tokens=tokens,
            temperature=temperature,
            duration_ms=duration_ms,
        )

    # ========== Tool Execution ==========

    def log_tool_execution(
        self,
        brain_name: str,
        tool_name: str,
        arguments: dict[str, Any],
        result: Any,
        success: bool = True,
        duration_ms: Optional[int] = None,
    ):
        """Log tool execution."""
        # Log to narrative
        self.narrative_logger.log_tool_use(brain_name, tool_name, arguments, result)

        # Add to current module
        if self._current_exec_id:
            self.journal.add_tool_execution(
                exec_id=self._current_exec_id,
                tool_name=tool_name,
                arguments=arguments,
                result=result,
                success=success,
                duration_ms=duration_ms,
            )

    # ========== Brain Flow ==========

    def log_brain_activation(
        self, brain_name: str, transition: int, max_transitions: int
    ):
        """Log brain activation."""
        self.narrative_logger.log_brain_activation(
            brain_name, transition, max_transitions
        )
        # Brain activations are session-level, not module-level

    def log_brain_transition(self, from_brain: str, to_brain: str):
        """Log brain transition."""
        self.narrative_logger.log_brain_transition(from_brain, to_brain)
        self.journal.add_brain_transition(from_brain, to_brain)

    # ========== Passthrough Methods ==========

    def log_info(self, message: str):
        """Log info to narrative only."""
        self.narrative_logger.log_info(message)
        # Could parse for module-relevant info
        if self._current_exec_id and any(
            keyword in message.lower() for keyword in ["result", "output", "found"]
        ):
            self.add_module_reasoning(message)

    def log_agent_monologue(self, thought: str):
        """Log agent thoughts."""
        self.narrative_logger.log_agent_monologue(thought)
        # Add to reasoning if in module
        if self._current_exec_id:
            self.add_module_reasoning(thought)

    def log_brain_thinking(self, brain_name: str, thought: str):
        """Log brain thoughts."""
        self.narrative_logger.log_brain_thinking(brain_name, thought)
        # Add to reasoning if in module
        if self._current_exec_id:
            self.add_module_reasoning(f"[{brain_name}] {thought}")

    def log_agent_awakening(self, message: str):
        """Log awakening."""
        self.narrative_logger.log_agent_awakening(message)

    def log_completion(self, status: str, transitions: int):
        """Log completion."""
        self.narrative_logger.log_completion(status, transitions)

    def log_mail_received(self, from_email: str, subject: str, body: str):
        """Log mail received."""
        self.narrative_logger.log_mail_received(from_email, subject, body)

    def log_brain_decision(
        self,
        brain_name: str,
        decision: str,
        next_brain: Optional[str] = None,
        reasoning: str = "",
    ):
        """Log brain decision."""
        self.narrative_logger.log_brain_decision(
            brain_name, decision, next_brain, reasoning
        )

        if decision == "transition" and next_brain:
            self.journal.add_brain_transition(brain_name, next_brain, reasoning)

    def log_tool_use(
        self, brain_name: str, tool_name: str, args: dict[str, Any], result: Any
    ):
        """Log tool use (compatibility)."""
        self.log_tool_execution(brain_name, tool_name, args, result)

    def close(self):
        """Close both loggers."""
        self.journal.close()
        if hasattr(self.narrative_logger, "close"):
            self.narrative_logger.close()


def create_mbrain_hierarchical_logger(
    project_id: str,
    agent_id: str,
    agent_email: str = "",
    agent_type: str = "",
    **kwargs,
) -> MBrainHierarchicalLogger:
    """Factory function to create a hierarchical logger."""
    return MBrainHierarchicalLogger(
        project_id=project_id,
        agent_id=agent_id,
        agent_email=agent_email,
        agent_type=agent_type,
        **kwargs,
    )
