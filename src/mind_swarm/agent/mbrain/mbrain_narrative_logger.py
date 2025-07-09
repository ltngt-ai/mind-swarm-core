"""Enhanced narrative logging for M-Brain agents.

Extends the base narrative logger to show activities from multiple brains.
"""

from typing import Any

from mind_swarm.core.logging import AgentNarrativeLogger

from .brain_config import BrainRole


class MBrainNarrativeLogger(AgentNarrativeLogger):
    """Enhanced narrative logger for multi-brain agents.

    This extends the base narrative logger to track and display
    activities from multiple brains in a coherent way.
    """

    def log_brain_awakening(
        self, agent_id: str, brain_role: BrainRole, reason: str = ""
    ) -> None:
        """Log when a specific brain wakes up."""
        brain_emoji = self._get_brain_emoji(brain_role)
        separator = self._get_brain_separator(brain_role)

        # Add separator before awakening
        self._write_line(agent_id, separator, None)

        message = f"{brain_emoji} {brain_role.value.upper()} BRAIN AWAKENING"
        if reason:
            message += f": {reason}"

        self._write_line(agent_id, message, None)

    def log_brain_thinking(
        self, agent_id: str, brain_role: BrainRole, thought: str
    ) -> None:
        """Log what a specific brain is thinking."""
        brain_emoji = self._get_brain_emoji(brain_role)
        brain_prefix = f"[{brain_role.value}]"

        # Split into lines and indent
        lines = thought.strip().split("\n")
        formatted = f"{brain_emoji} {brain_prefix} {lines[0]}"
        for line in lines[1:]:
            formatted += f"\n    {line}"

        self._write_line(agent_id, formatted, None)

    def log_brain_communication(
        self,
        agent_id: str,
        from_brain: BrainRole,
        to_brain: BrainRole,
        message_type: str,
        content: str,
    ) -> None:
        """Log communication between brains."""
        from_emoji = self._get_brain_emoji(from_brain)
        to_emoji = self._get_brain_emoji(to_brain)

        message = (
            f"{from_emoji}→{to_emoji} "
            f"{from_brain.value} to {to_brain.value} ({message_type}): "
            f"{content}"
        )

        self._write_line(agent_id, message, None)

    def log_brain_phase(
        self, agent_id: str, phase: str, brain_role: BrainRole | None = None
    ) -> None:
        """Log phase transitions in brain coordination."""
        if brain_role:
            brain_emoji = self._get_brain_emoji(brain_role)
            separator = self._get_brain_separator(brain_role)
            # Add separator line before phase
            self._write_line(agent_id, separator, None)
            message = (
                f"══════ {brain_emoji} {brain_role.value.upper()} PHASE: {phase} ══════"
            )
        else:
            message = f"══════ PHASE: {phase} ══════"

        self._write_line(agent_id, message, None)

    def log_feedback_loop(
        self, agent_id: str, loop_number: int, info_needed: str
    ) -> None:
        """Log feedback loop between brains."""
        message = (
            f"🔄 FEEDBACK LOOP {loop_number}: "
            f"Doer needs more info about: {info_needed}"
        )
        self._write_line(agent_id, message, None)

    def log_static_memory(
        self, agent_id: str, brain_role: BrainRole, static_memory_packs: dict[str, Any]
    ) -> None:
        """Log the static memory content for a brain."""
        if not static_memory_packs:
            return

        brain_emoji = self._get_brain_emoji(brain_role)
        separator = self._get_brain_separator(brain_role)

        self._write_line(agent_id, separator, None)
        self._write_line(
            agent_id,
            f"{brain_emoji} {brain_role.value.upper()} BRAIN STATIC MEMORY:",
            None,
        )

        for pack_id, pack in static_memory_packs.items():
            self._write_line(agent_id, f"\n📦 {pack.get('title', pack_id)}:", None)
            # Log the first part of the content, similar to system prompt
            content = pack.get("content", "")
            if content:
                # Split by lines and show first 20 lines or 1000 chars, whichever is shorter
                lines = content.split("\n")
                preview_lines = lines[:20]
                preview = "\n".join(preview_lines)
                if len(preview) > 1000:
                    preview = preview[:1000] + "..."
                elif len(lines) > 20:
                    preview += "\n..."

                # Indent the content
                indented = "\n".join(f"  {line}" for line in preview.split("\n"))
                self._write_line(agent_id, indented, None)

        self._write_line(agent_id, separator, None)

    def log_brain_summary(self, agent_id: str, brain_states: dict[str, Any]) -> None:
        """Log summary of all brain states."""
        self._write_line(agent_id, "\n═══ BRAIN STATUS SUMMARY ═══", None)

        for brain_name, state in brain_states.items():
            if state.get("registered"):
                config = state.get("config", {})
                if hasattr(config, "model_id"):
                    # It's a BrainConfig object
                    self._write_line(
                        agent_id,
                        f"  • {brain_name}: {config.model_id} "
                        f"(temp={config.temperature})",
                        None,
                    )
                    # Log static memory if present
                    if hasattr(config, "static_memory") and config.static_memory:
                        knowledge_packs = config.static_memory.get(
                            "knowledge_packs", []
                        )
                        if knowledge_packs:
                            self._write_line(
                                agent_id,
                                f"    Static Memory: {', '.join(knowledge_packs)}",
                                None,
                            )
                else:
                    # It's a dict
                    self._write_line(
                        agent_id,
                        f"  • {brain_name}: {config.get('model_id', 'unknown')} "
                        f"(temp={config.get('temperature', 0.7)})",
                        None,
                    )

    def log_dspy_module_execution(
        self,
        agent_id: str,
        brain_role: BrainRole,
        module_name: str,
        input_data: dict[str, Any] | None = None,
        output_data: dict[str, Any] | None = None,
    ) -> None:
        """Log DSPy module execution within a brain."""
        from mind_swarm.agent.ai_execution.dspy_loop.dspy_log_formatter import (
            format_dspy_module_execution,
        )

        brain_emoji = self._get_brain_emoji(brain_role)

        # Format the module execution
        formatted = format_dspy_module_execution(
            module_name,
            input_data or {},
            output_data or {},
        )

        # Add brain context to each line
        lines = formatted.split("\n")
        first_line = f"{brain_emoji} [{brain_role.value}] {lines[0]}"
        self._write_line(agent_id, first_line, None)

        # Indent subsequent lines
        for line in lines[1:]:
            self._write_line(agent_id, f"    {line}", None)

    def _get_brain_emoji(self, role: BrainRole) -> str:
        """Get emoji for brain role."""
        emoji_map = {
            BrainRole.KNOWLEDGE: "🧠",
            BrainRole.DOER: "⚡",
            BrainRole.REVIEWER: "🔍",
            BrainRole.PLANNER: "📋",
            BrainRole.MEMORY: "💾",
        }
        return emoji_map.get(role, "🤖")

    def _get_brain_separator(self, role: BrainRole) -> str:
        """Get separator line for brain role."""
        emoji = self._get_brain_emoji(role)
        # Create a nice separator with the brain emoji
        return f"\n{'─' * 20} {emoji} {role.value.upper()} BRAIN {emoji} {'─' * 20}"

    def log_brain_transition(
        self, agent_id: str, from_role: BrainRole | None, to_role: BrainRole
    ) -> None:
        """Log transition between brains with visual separator."""
        if from_role:
            # Show transition
            from_emoji = self._get_brain_emoji(from_role)
            to_emoji = self._get_brain_emoji(to_role)
            transition = f"{from_emoji}{'→' * 10}{to_emoji}"
            self._write_line(agent_id, f"\n{transition * 5}\n", None)

        # Add the new brain's separator
        separator = self._get_brain_separator(to_role)
        self._write_line(agent_id, separator, None)

    # Override base methods to add brain context when available

    def log_agent_monologue(
        self, agent_id: str, monologue: str, agent_name: str | None = None
    ) -> None:
        """Log agent's internal monologue."""
        # For M-brain agents, we use log_brain_thinking for brain-specific logs
        super().log_agent_monologue(agent_id, monologue, agent_name)

    def log_tool_use(
        self,
        agent_id: str,
        tool_name: str,
        purpose: str,
        args: dict[str, Any],
        agent_name: str | None = None,
    ) -> None:
        """Log tool usage."""
        # For M-brain agents, brain context is handled separately
        super().log_tool_use(agent_id, tool_name, purpose, args, agent_name)
