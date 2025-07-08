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
        message = f"{brain_emoji} {brain_role.value.upper()} BRAIN AWAKENING"
        if reason:
            message += f": {reason}"

        self._write_to_log(agent_id, message)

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

        self._write_to_log(agent_id, formatted)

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
            f"{content[:100]}..."
        )

        self._write_to_log(agent_id, message)

    def log_brain_phase(
        self, agent_id: str, phase: str, brain_role: BrainRole | None = None
    ) -> None:
        """Log phase transitions in brain coordination."""
        if brain_role:
            brain_emoji = self._get_brain_emoji(brain_role)
            message = (
                f"══════ {brain_emoji} {brain_role.value.upper()} PHASE: {phase} ══════"
            )
        else:
            message = f"══════ PHASE: {phase} ══════"

        self._write_to_log(agent_id, message)

    def log_feedback_loop(
        self, agent_id: str, loop_number: int, info_needed: str
    ) -> None:
        """Log feedback loop between brains."""
        message = (
            f"🔄 FEEDBACK LOOP {loop_number}: "
            f"Doer needs more info about: {info_needed}"
        )
        self._write_to_log(agent_id, message)

    def log_brain_summary(self, agent_id: str, brain_states: dict[str, Any]) -> None:
        """Log summary of all brain states."""
        self._write_to_log(agent_id, "\n═══ BRAIN STATUS SUMMARY ═══")

        for brain_name, state in brain_states.items():
            if state.get("registered"):
                config = state.get("config", {})
                self._write_to_log(
                    agent_id,
                    f"  • {brain_name}: {config.get('model_id', 'unknown')} "
                    f"(temp={config.get('temperature', 0.7)})",
                )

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

    # Override base methods to add brain context when available

    def log_agent_monologue(
        self, agent_id: str, monologue: str, brain_role: BrainRole | None = None
    ) -> None:
        """Log agent's internal monologue with optional brain context."""
        if brain_role:
            self.log_brain_thinking(agent_id, brain_role, monologue)
        else:
            super().log_agent_monologue(agent_id, monologue)

    def log_tool_use(
        self,
        agent_id: str,
        tool_name: str,
        tool_args: dict[str, Any],
        context: str = "",
        brain_role: BrainRole | None = None,
    ) -> None:
        """Log tool usage with optional brain context."""
        if brain_role:
            brain_emoji = self._get_brain_emoji(brain_role)
            brain_prefix = f"{brain_emoji} [{brain_role.value}]"

            # Modify the tool use message
            tool_msg = f"{brain_prefix} 🔧 Using tool: {tool_name}"
            self._write_to_log(agent_id, tool_msg)

            # Rest of the implementation
            super().log_tool_use(agent_id, tool_name, tool_args, context)
        else:
            super().log_tool_use(agent_id, tool_name, tool_args, context)
