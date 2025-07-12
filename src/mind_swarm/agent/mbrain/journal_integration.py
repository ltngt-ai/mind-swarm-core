"""Integration module to bridge enhanced journal with existing M-brain components.

This module provides adapters and utilities to integrate the EnhancedMBrainJournal
with the existing narrative logger and M-brain execution flow.
"""

import time
from typing import Any

from mind_swarm.agent.mbrain.enhanced_journal import EnhancedMBrainJournal
from mind_swarm.agent.mbrain.mbrain_narrative_logger import MBrainNarrativeLogger
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class JournalAdapter:
    """Adapter to capture narrative log data into the enhanced journal format."""

    def __init__(self, journal: EnhancedMBrainJournal) -> None:
        self.journal = journal
        self._llm_call_start: dict[str, dict[str, Any]] = {}

    def capture_llm_call_start(
        self,
        brain_name: str,
        model: str,
        module_context: str,
        prompt: str,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> str:
        """Record the start of an LLM call."""
        call_id = f"{brain_name}_{time.time()}"
        self._llm_call_start[call_id] = {
            "brain_name": brain_name,
            "model": model,
            "module_context": module_context,
            "prompt": prompt,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "start_time": time.time(),
        }
        return call_id

    def capture_llm_call_end(
        self,
        call_id: str,
        response: str,
        tokens_used: dict[str, int] | None = None,
        error: str | None = None,
    ) -> None:
        """Record the end of an LLM call."""
        if call_id not in self._llm_call_start:
            logger.warning(f"LLM call end without start: {call_id}")
            return

        start_data = self._llm_call_start.pop(call_id)
        duration_ms = int((time.time() - start_data["start_time"]) * 1000)

        self.journal.llm_call(
            brain_name=start_data["brain_name"],
            model=start_data["model"],
            module_context=start_data["module_context"],
            prompt=start_data["prompt"],
            response=response,
            temperature=start_data["temperature"],
            max_tokens=start_data["max_tokens"],
            tokens_used=tokens_used,
            duration_ms=duration_ms,
            error=error,
        )

    def capture_message(
        self,
        from_agent: str,
        to_agent: str,
        subject: str,
        body: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Capture incoming message."""
        self.journal.message_received(
            from_agent=from_agent,
            to_agent=to_agent,
            subject=subject,
            body=body,
            metadata=metadata,
        )

    def capture_thought(
        self,
        brain_name: str,
        thought_type: str,
        content: str,
        context: dict[str, Any] | None = None,
    ) -> None:
        """Capture agent thought/reasoning."""
        self.journal.agent_thought(
            brain_name=brain_name,
            thought_type=thought_type,
            content=content,
            context=context,
        )

    def capture_memory_state(
        self, brain_name: str, memory_type: str, memory_data: dict[str, Any]
    ):
        """Capture memory state from narrative logger format."""
        # Extract token count and entries
        total_tokens = memory_data.get("total_tokens", 0)
        entries = memory_data.get("entries", [])
        curation_applied = memory_data.get("curation_applied", False)
        curation_summary = memory_data.get("curation_summary")

        # Transform entries to enhanced format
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


class EnhancedNarrativeLogger(MBrainNarrativeLogger):
    """Extended narrative logger that also writes to enhanced journal."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        # Extract our custom parameters before passing to parent
        agent_email = kwargs.pop("agent_email", "")
        agent_type = kwargs.pop("agent_type", "")

        # Call parent with only the parameters it expects
        super().__init__(*args, **kwargs)

        # Get project_id and agent_id from kwargs or args
        project_id = kwargs.get("project_id", "unknown")
        agent_id = kwargs.get("agent_id", "unknown")

        # Create enhanced journal with all parameters
        self.enhanced_journal = EnhancedMBrainJournal(
            project_id=project_id,
            agent_id=agent_id,
            agent_email=agent_email,
            agent_type=agent_type,
        )

        self.adapter = JournalAdapter(self.enhanced_journal)

    def log_llm_call(
        self,
        prompt: str,
        response: str,
        model: str | None = None,
        tokens_used: dict[str, int] | None = None,
        module_name: str | None = None,
    ) -> None:
        """Override to capture LLM calls in journal."""
        # Call parent implementation
        super().log_llm_call(prompt, response, model, tokens_used, module_name)

        # Capture in enhanced journal with basic info
        self.enhanced_journal.llm_call(
            brain_name="unknown",  # We don't have brain_name in this signature
            model=model or "unknown",
            module_context=module_name or "unknown",
            prompt=prompt,
            response=response,
            tokens_used=tokens_used,
        )

    def log_llm_call_extended(
        self,
        brain_name: str,
        model: str,
        module_name: str | None = None,
        module_context: str | None = None,
        prompt: str = "",
        response: str = "",
        temperature: float = 0.0,
        max_tokens: int | None = None,
        tokens_used: dict[str, int] | None = None,
        duration_ms: int | None = None,
        error: str | None = None,
    ) -> None:
        """Extended LLM call logging with additional context."""
        # Handle both module_name and module_context parameters
        context = module_context or module_name or "unknown"

        # Call the standard log_llm_call for parent compatibility
        self.log_llm_call(prompt, response, model, tokens_used, context)

        # Capture extended info in enhanced journal
        self.enhanced_journal.llm_call(
            brain_name=brain_name,
            model=model,
            module_context=context,
            prompt=prompt,
            response=response,
            temperature=temperature,
            max_tokens=max_tokens,
            tokens_used=tokens_used,
            duration_ms=duration_ms,
            error=error,
        )

    def log_memory_state(
        self, brain_name: str, memory_type: str, memory_data: dict[str, Any]
    ) -> None:
        """Override to capture memory state in journal."""
        # Call parent implementation
        super().log_memory_state(brain_name, memory_type, memory_data)

        # Capture in enhanced journal
        self.adapter.capture_memory_state(brain_name, memory_type, memory_data)

    def log_brain_activation(
        self, brain_name: str, transition: int, max_transitions: int
    ) -> None:
        """Override to capture brain activation in journal."""
        # Call parent implementation
        super().log_brain_activation(brain_name, transition, max_transitions)

        # Capture in enhanced journal
        message = f"transition {transition}/{max_transitions}"
        self.enhanced_journal.brain_activated(brain_name, message, None)

    def log_brain_decision(
        self,
        brain_name: str,
        decision: str,
        next_brain: str | None = None,
        reasoning: str = "",
        context: dict[str, Any] | None = None,
    ) -> None:
        """Capture brain decision in journal."""
        # This method doesn't exist in parent, so no super() call

        # Capture in enhanced journal
        self.enhanced_journal.brain_decision(
            brain_name, decision, next_brain, reasoning, context
        )

    def log_tool_execution(
        self,
        brain_name: str,
        tool_name: str,
        arguments: dict[str, Any],
        result: Any,
        success: bool = True,
        duration_ms: int | None = None,
    ) -> None:
        """Log tool execution."""
        # Note: This might not exist in parent, but we can add it
        self.enhanced_journal.tool_executed(
            brain_name, tool_name, arguments, result, success, duration_ms
        )

    def log_message_received(
        self,
        from_agent: str,
        to_agent: str,
        subject: str,
        body: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Log incoming message."""
        # This method doesn't exist in parent, so no super() call

        # Capture in enhanced journal
        self.adapter.capture_message(from_agent, to_agent, subject, body, metadata)

    def log_agent_thought(
        self,
        brain_name: str,
        thought_type: str,
        content: str,
        context: dict[str, Any] | None = None,
    ) -> None:
        """Log agent thought/reasoning."""
        # Capture in enhanced journal
        self.adapter.capture_thought(brain_name, thought_type, content, context)

    def log_agent_awakening(self, message: str) -> None:
        """Log agent awakening."""
        if hasattr(super(), "log_agent_awakening"):
            super().log_agent_awakening(message)

        self.enhanced_journal.agent_thought(
            brain_name="system", thought_type="awakening", content=message
        )

    def log_agent_monologue(self, message: str, brain_name: str | None = None) -> None:
        """Log agent monologue/thoughts."""
        if hasattr(super(), "log_agent_monologue"):
            # Parent only accepts one argument
            super().log_agent_monologue(message)

        self.enhanced_journal.agent_thought(
            brain_name=brain_name or "system", thought_type="monologue", content=message
        )

    def log_info(self, message: str) -> None:
        """Log general info."""
        if hasattr(super(), "log_info"):
            super().log_info(message)

        self.enhanced_journal.agent_thought(
            brain_name="system", thought_type="info", content=message
        )

    def log_brain_thinking(self, brain_name: str, message: str) -> None:
        """Log brain thinking."""
        if hasattr(super(), "log_brain_thinking"):
            super().log_brain_thinking(brain_name, message)

        self.enhanced_journal.agent_thought(
            brain_name=brain_name, thought_type="thinking", content=message
        )

    def log_brain_transition(
        self, from_brain: str, to_brain: str, reason: str = ""
    ) -> None:
        """Log brain transition."""
        if hasattr(super(), "log_brain_transition"):
            # Parent only accepts from_brain and to_brain
            super().log_brain_transition(from_brain, to_brain)

        self.enhanced_journal.brain_decision(
            brain_name=from_brain,
            decision="transition",
            next_brain=to_brain,
            reasoning=reason,
        )

    def log_completion(self, status: str, transitions: int) -> None:
        """Log completion."""
        if hasattr(super(), "log_completion"):
            super().log_completion(status, transitions)

        message = f"{status} (transitions: {transitions})"
        self.enhanced_journal.agent_thought(
            brain_name="system", thought_type="completion", content=message
        )

    def log_tool_use(
        self, brain_name: str, tool_name: str, args: dict[str, Any], result: Any
    ):
        """Log tool use."""
        if hasattr(super(), "log_tool_use"):
            super().log_tool_use(brain_name, tool_name, args, result)

        # Also log as tool execution for journal
        self.log_tool_execution(
            brain_name=brain_name,
            tool_name=tool_name,
            arguments=args,
            result=result,
            success=True,
        )

    def close(self) -> None:
        """Save journal summary on close."""
        self.enhanced_journal.save_summary()
        if hasattr(super(), "close"):
            super().close()


def create_mbrain_logger(
    project_id: str,
    agent_id: str,
    agent_email: str = "",
    agent_type: str = "",
    **kwargs,
) -> EnhancedNarrativeLogger:
    """Factory function to create an enhanced M-brain logger."""
    return EnhancedNarrativeLogger(
        project_id=project_id,
        agent_id=agent_id,
        agent_email=agent_email,
        agent_type=agent_type,
        **kwargs,
    )
