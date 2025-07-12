"""M-Brain Journal Logger that combines narrative logging with structured journal entries.

This logger maintains the narrative log for human readability while also creating
structured journal entries for meaningful events only.
"""

import time
from typing import Any

from mind_swarm.agent.mbrain.enhanced_journal import EnhancedMBrainJournal
from mind_swarm.agent.mbrain.mbrain_narrative_logger_enhanced import (
    MBrainNarrativeLoggerEnhanced,
)
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class MBrainJournalLogger:
    """Combined logger that maintains both narrative and structured journal."""

    def __init__(
        self,
        project_id: str,
        agent_id: str,
        agent_email: str = "",
        agent_type: str = "",
        logs_to: str = "mbrain_agents",
    ):
        """Initialize both loggers."""
        # Create the narrative logger for human-readable output
        self.narrative_logger = MBrainNarrativeLoggerEnhanced(
            agent_id=agent_id, project_id=project_id, logs_to=logs_to
        )

        # Create the enhanced journal for structured data
        self.journal = EnhancedMBrainJournal(
            project_id=project_id,
            agent_id=agent_id,
            agent_email=agent_email,
            agent_type=agent_type,
        )

        # Track LLM call timing
        self._llm_call_start: dict[str, float] = {}

        # Track current configuration for session metadata
        self._brain_config: list[dict[str, Any]] = []
        self._tool_sets: list[str] = []
        self._knowledge_packs: list[str] = []

    def set_session_metadata(
        self,
        brain_config: list[dict[str, Any]] | None = None,
        tool_sets: list[str] | None = None,
        knowledge_packs: list[str] | None = None,
    ) -> None:
        """Set session metadata for the journal."""
        if brain_config:
            self._brain_config = brain_config
        if tool_sets:
            self._tool_sets = tool_sets
        if knowledge_packs:
            self._knowledge_packs = knowledge_packs

        # Update session metadata in journal
        self.journal.session_started(
            agent_email=self.journal.agent_email,
            agent_type=self.journal.agent_type,
            brain_config=self._brain_config,
            tool_sets=self._tool_sets,
            knowledge_packs=self._knowledge_packs,
        )

    # ========== Narrative Logger Pass-through Methods ==========
    # These just write to the narrative log, no journal entries

    def log_info(self, message: str) -> None:
        """Log info to narrative only."""
        self.narrative_logger.log_info(message)

    def log_agent_monologue(self, thought: str) -> None:
        """Log agent thoughts to narrative only."""
        self.narrative_logger.log_agent_monologue(thought)

    def log_brain_thinking(self, brain_name: str, thought: str) -> None:
        """Log brain thoughts to narrative only."""
        self.narrative_logger.log_brain_thinking(brain_name, thought)

    def log_completion(self, status: str, transitions: int | None = None) -> None:
        """Log completion to narrative and journal."""
        if transitions is not None:
            # Called with (status, transitions)
            self.narrative_logger.log_completion(status, transitions)
            message = f"Completed: {status} (Transitions: {transitions})"
        else:
            # Legacy call with just status
            self.narrative_logger.log_completion(status, 0)
            message = f"Completed: {status}"

        # Also log to journal as a completion event
        self.journal.agent_thought(
            brain_name="system", thought_type="completion", content=message
        )

    # ========== Events that create journal entries ==========

    def log_agent_awakening(self, message: str) -> None:
        """Log awakening to both narrative and journal."""
        self.narrative_logger.log_agent_awakening(message)
        self.journal.agent_thought(
            brain_name="system", thought_type="awakening", content=message
        )

    def log_brain_activation(
        self,
        brain_name: str,
        message_or_transition: Any,
        max_transitions: int | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        """Log brain activation to both."""
        # Handle both call signatures
        if isinstance(message_or_transition, str):
            # Called with (brain_name, message, context)
            message = message_or_transition
            transition = 1
            max_trans = max_transitions or 100
        else:
            # Called with (brain_name, transition, max_transitions)
            transition = message_or_transition
            max_trans = max_transitions or 100
            message = f"Activation {transition}/{max_trans}"

        # Log to narrative with its expected signature
        self.narrative_logger.log_brain_activation(brain_name, transition, max_trans)
        # Log to journal with message
        self.journal.brain_activated(brain_name, message, context)

    def log_brain_decision(
        self,
        brain_name: str,
        decision: str,
        next_brain: str | None = None,
        reasoning: str = "",
        context: dict[str, Any] | None = None,
    ) -> None:
        """Log brain decision to journal."""
        # log_brain_decision doesn't exist in parent narrative logger
        # Just log to journal
        self.journal.brain_decision(
            brain_name, decision, next_brain, reasoning, context
        )

    def log_brain_transition(self, from_brain: str, to_brain: str) -> None:
        """Log brain transition to both."""
        self.narrative_logger.log_brain_transition(from_brain, to_brain)
        self.journal.brain_decision(
            brain_name=from_brain,
            decision="transition",
            next_brain=to_brain,
            reasoning="",
        )

    def log_mail_received(
        self,
        from_email: str,
        to_email: str,
        subject: str,
        body: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log mail to both."""
        # Convert to parent's expected format (mail_count: int, summary: str)
        summary = f"From: {from_email}, Subject: {subject}"
        self.narrative_logger.log_mail_received(1, summary)
        self.journal.message_received(from_email, to_email, subject, body, metadata)

    def log_memory_state(
        self, brain_name: str, memory_type: str, memory_data: dict[str, Any]
    ) -> None:
        """Log memory state to both."""
        # Extract tokens and budget for narrative logger
        tokens = (
            memory_data.get("total_tokens", 0) if isinstance(memory_data, dict) else 0
        )
        budget = (
            memory_data.get("budget_remaining", 0)
            if isinstance(memory_data, dict)
            else 0
        )
        self.narrative_logger.log_memory_state(memory_type, tokens, budget)

        # Extract data for journal
        total_tokens = memory_data.get("total_tokens", 0)
        entries = memory_data.get("entries", [])
        curation_applied = memory_data.get("curation_applied", False)
        curation_summary = memory_data.get("curation_summary")

        # Transform entries
        memory_entries = []
        for entry in entries:
            memory_entries.append(
                {
                    "type": entry.get("type", "unknown"),
                    "content": entry.get("content", ""),
                    "summary": entry.get("summary"),
                    "tokens": entry.get("tokens", 0),
                    "priority": entry.get("priority", 0.5),
                    "metadata": entry.get("metadata", {}),
                }
            )

        self.journal.memory_snapshot(
            brain_name=brain_name,
            memory_type=memory_type,
            total_tokens=total_tokens,
            memory_entries=memory_entries,
            curation_applied=curation_applied,
            curation_summary=curation_summary,
        )

    def log_llm_call_start(
        self,
        brain_name: str,
        model: str,
        module_name: str,
        prompt: str,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> str:
        """Start tracking an LLM call."""
        call_id = f"{brain_name}_{module_name}_{time.time()}"
        self._llm_call_start[call_id] = time.time()

        # Store the call details for when it completes
        self._llm_call_data = {
            "brain_name": brain_name,
            "model": model,
            "module_name": module_name,
            "prompt": prompt,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        return call_id

    def log_llm_call(
        self,
        brain_name: str,
        model: str,
        module_name: str,
        prompt: str,
        response: str,
        temperature: float = 0.0,
        max_tokens: int | None = None,
        tokens_used: dict[str, int] | None = None,
        duration_ms: int | None = None,
        error: str | None = None,
    ) -> None:
        """Log complete LLM call to both."""
        # Log to narrative with its expected signature
        self.narrative_logger.log_llm_call(
            prompt=prompt,
            response=response,
            model=model,
            tokens_used=tokens_used,
            module_name=module_name,
        )

        # Log to journal
        self.journal.llm_call(
            brain_name=brain_name,
            model=model,
            module_context=module_name,
            prompt=prompt,
            response=response,
            temperature=temperature,
            max_tokens=max_tokens,
            tokens_used=tokens_used,
            duration_ms=duration_ms,
            error=error,
        )

    def log_tool_use(
        self, brain_name: str, tool_name: str, args: dict[str, Any], result: Any
    ) -> None:
        """Log tool use to both."""
        self.narrative_logger.log_tool_use(brain_name, tool_name, args, result)

        # Tool execution is logged separately by the tool executor
        # This is just for narrative consistency

    def log_tool_execution(
        self,
        brain_name: str,
        tool_name: str,
        arguments: dict[str, Any],
        result: Any,
        success: bool = True,
        duration_ms: int | None = None,
    ) -> None:
        """Log tool execution to journal."""
        self.journal.tool_executed(
            brain_name=brain_name,
            tool_name=tool_name,
            arguments=arguments,
            result=result,
            success=success,
            duration_ms=duration_ms,
        )

    def log_task_update(
        self,
        brain_name: str,
        operation: str,
        task_id: str | None = None,
        task_description: str = "",
        old_state: dict[str, Any] | None = None,
        new_state: dict[str, Any] | None = None,
        full_task_list: list[dict[str, Any]] | None = None,
    ) -> None:
        """Log task list update to journal."""
        self.journal.task_list_updated(
            brain_name=brain_name,
            operation=operation,
            task_id=task_id,
            task_description=task_description,
            old_state=old_state,
            new_state=new_state,
            full_task_list=full_task_list,
        )

    def log_configuration_summary(self, config_data: dict[str, Any]) -> None:
        """Log configuration as a single journal entry."""
        # This captures all the startup configuration info as one event
        self.journal.agent_thought(
            brain_name="system",
            thought_type="configuration",
            content=f"M-Brain Configuration: {config_data}",
        )

    def close(self) -> None:
        """Close both loggers."""
        self.journal.save_summary()
        if hasattr(self.narrative_logger, "close"):
            self.narrative_logger.close()


def create_mbrain_journal_logger(
    project_id: str,
    agent_id: str,
    agent_email: str = "",
    agent_type: str = "",
    **kwargs: Any,
) -> MBrainJournalLogger:
    """Factory function to create an M-brain journal logger."""
    return MBrainJournalLogger(
        project_id=project_id,
        agent_id=agent_id,
        agent_email=agent_email,
        agent_type=agent_type,
        **kwargs,
    )
