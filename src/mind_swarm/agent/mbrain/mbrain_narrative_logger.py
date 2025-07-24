"""
M-brain specific narrative logger.

Creates human-readable log files for M-brain agents that track
brain transitions, thoughts, and actions.
"""

import os
from datetime import datetime
from pathlib import Path
from typing import Any, TextIO

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class MBrainNarrativeLogger:
    """Narrative logger specifically for M-brain agents."""

    def __init__(
        self,
        agent_id: str,
        subspace_name: str,
        logs_to: str = "mbrain_agents",
        agent_home_path: str | None = None,
    ):
        """
        Initialize M-brain narrative logger.

        Args:
            agent_id: The M-brain agent ID
            subspace_name: Subspace name the agent belongs to
            logs_to: Subdirectory under logs/agents/ for this agent type
        """
        self.agent_id = agent_id
        self.subspace_name = subspace_name
        self.logs_to = logs_to

        # Module context tracking for LLM calls (used by enhanced logger)
        self._current_module_context: str | None = None

        # Determine log directory
        if agent_home_path:
            # Use agent home directory for persistent storage
            self.log_dir = Path(agent_home_path) / "logs"
        else:
            # Fallback to system logs directory via PathManager
            try:
                from mind_swarm.services.path_manager import get_path_manager

                path_manager = get_path_manager()

                server_port = int(os.environ.get("MIND_SWARM_PORT", "8000"))
                if server_port != 8000:
                    base_log_dir = path_manager.get_agent_logs_by_port_path(server_port)
                else:
                    base_log_dir = path_manager.get_system_logs_path() / "agents"

                # Create subdirectory for this agent type
                self.log_dir = base_log_dir / logs_to
            except Exception:
                # Ultimate fallback if PathManager not available
                server_port_str = os.environ.get("MIND_SWARM_PORT", "8000")
                if server_port_str != "8000":
                    base_log_dir = (
                        Path(os.getcwd()) / "logs" / f"agents_port{server_port_str}"
                    )
                else:
                    base_log_dir = Path(os.getcwd()) / "logs" / "agents"
                self.log_dir = base_log_dir / logs_to

        self.log_dir.mkdir(parents=True, exist_ok=True)

        # Create log file with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_file = self.log_dir / f"agent_{agent_id}_{timestamp}.narrative.log"

        # Open file handle
        self.file_handle: TextIO | None = None
        self._open_log_file()

        # Write header
        self._write_header()

    def _open_log_file(self) -> None:
        """Open the log file for writing."""
        try:
            self.file_handle = open(self.log_file, "w", encoding="utf-8", buffering=1)
        except Exception as e:
            logger.error(f"Failed to open narrative log file: {e}")

    def _write_header(self) -> None:
        """Write the log file header."""
        header = f"""
════════════════════════════════════════════════════════════
   🧠 M-BRAIN AGENT NARRATIVE LOG
   Agent ID: {self.agent_id}
   Subspace: {self.subspace_name}
   Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
════════════════════════════════════════════════════════════

"""
        self._write_raw(header)

    def _write_raw(self, text: str) -> None:
        """Write raw text to the log file."""
        if self.file_handle and not self.file_handle.closed:
            try:
                self.file_handle.write(text)
                self.file_handle.flush()
            except Exception as e:
                logger.error(f"Failed to write to narrative log: {e}")

    def _write_line(self, line: str, prefix: str = "") -> None:
        """Write a single line with timestamp."""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        if prefix:
            self._write_raw(f"[{timestamp}] {prefix} {line}\n")
        else:
            self._write_raw(f"[{timestamp}] {line}\n")

    def log_agent_awakening(self, reason: str) -> None:
        """Log when the M-brain agent wakes up."""
        self._write_line(f"🌅 AWAKENING: {reason}", "WAKE")

    def log_agent_monologue(self, thought: str) -> None:
        """Log what the agent is thinking."""
        self._write_line(f"💭 {thought}", "THINK")

    def log_info(self, info: str) -> None:
        """Log informational messages."""
        self._write_line(info, "INFO")

    def log_brain_activation(
        self, brain_name: str, transition: int, max_transitions: int
    ) -> None:
        """Log when a brain is activated."""
        # Add lighter visual separator for activation
        self._write_line("", "")  # Empty line before
        self._write_line("─" * 80, "BRAIN")
        self._write_line(
            f"🧠 ACTIVATING {brain_name.upper()} BRAIN (transition {transition}/{max_transitions})",
            "BRAIN",
        )
        self._write_line("─" * 80, "BRAIN")
        self._write_line("", "")  # Empty line after

    def log_brain_thinking(self, brain_name: str, thought: str) -> None:
        """Log what a specific brain is thinking."""
        # Format long text to 80 columns
        import textwrap

        # First line with brain name
        self._write_line(f"[{brain_name.upper()}] Thinking:", "BRAIN")

        # Process thought text line by line to preserve formatting
        lines = thought.split("\n")
        for original_line in lines:
            if original_line.strip():  # Non-empty line
                # Wrap each line separately to preserve paragraph structure
                wrapped_lines = textwrap.wrap(
                    original_line,
                    width=77,
                    initial_indent="   ",
                    subsequent_indent="   ",
                )
                for wrapped_line in wrapped_lines:
                    self._write_raw(wrapped_line + "\n")
            else:
                # Preserve empty lines
                self._write_raw("\n")

    def log_brain_transition(self, from_brain: str, to_brain: str) -> None:
        """Log brain transitions."""
        # Add visual separator for transitions
        self._write_line("", "")  # Empty line before
        self._write_line("═" * 80, "TRANS")
        self._write_line(
            f"🔄 BRAIN TRANSITION: {from_brain.upper()} → {to_brain.upper()}", "TRANS"
        )
        self._write_line("═" * 80, "TRANS")
        self._write_line("", "")  # Empty line after

    def log_tool_use(
        self, brain_name: str, tool_name: str, args: dict[str, Any], result: Any
    ) -> None:
        """Log tool execution by a brain."""
        self._write_line(f"🔧 [{brain_name}] Using tool: {tool_name}", "TOOL")
        self._write_line(f"   Args: {args}", "TOOL")
        self._write_line(f"   Result: {str(result)[:200]}...", "TOOL")

    def log_mail_received(self, mail_count: int, summary: str) -> None:
        """Log when mail is received."""
        self._write_line(f"📬 Received {mail_count} messages", "MAIL")
        if summary:
            self._write_line(f"   {summary}", "MAIL")

    def log_completion(self, status: str, transitions: int) -> None:
        """Log when processing is complete."""
        self._write_line(
            f"✅ COMPLETE: Status={status}, Transitions={transitions}", "DONE"
        )

    def log_llm_call(
        self,
        prompt: str,
        response: str,
        model: str | None = None,
        tokens_used: dict[str, int] | None = None,
        module_name: str | None = None,
    ) -> None:
        """Log an LLM call with prompt and response.

        Args:
            prompt: The prompt sent to the LLM
            response: The response from the LLM
            model: The model name (optional)
            tokens_used: Token usage dict with input/output/total (optional)
        """
        # Log the LLM call header with module context
        header_parts = ["🤖 LLM Call"]
        if module_name:
            header_parts.append(f"[{module_name}]")
        if model:
            header_parts.append(f"({model})")

        self._write_line(f"{' '.join(header_parts)}:", "LLM")

        # Log token usage if available
        if tokens_used:
            usage_str = []
            if "input" in tokens_used:
                usage_str.append(f"in={tokens_used['input']}")
            if "output" in tokens_used:
                usage_str.append(f"out={tokens_used['output']}")
            if "total" in tokens_used:
                usage_str.append(f"total={tokens_used['total']}")
            if usage_str:
                self._write_line(f"   Tokens: {', '.join(usage_str)}", "LLM")

        # Log prompt
        self._write_line("   === PROMPT ===", "LLM")
        self._format_and_write_text(prompt, prefix="   ")

        # Log response
        self._write_line("   === RESPONSE ===", "LLM")
        self._format_and_write_text(response, prefix="   ")
        self._write_line("   === END LLM CALL ===", "LLM")

    def _format_and_write_text(self, text: str, prefix: str = "") -> None:
        """Format and write multi-line text with proper indentation."""
        import textwrap

        lines = text.split("\n")
        for original_line in lines:
            if original_line.strip():  # Non-empty line
                # Wrap each line separately to preserve paragraph structure
                wrapped_lines = textwrap.wrap(
                    original_line,
                    width=77 - len(prefix),
                    initial_indent="",
                    subsequent_indent="",
                )
                for wrapped_line in wrapped_lines:
                    self._write_raw(prefix + wrapped_line + "\n")
            else:
                # Preserve empty lines
                self._write_raw(prefix + "\n")

    def close(self) -> None:
        """Close the log file."""
        if self.file_handle and not self.file_handle.closed:
            self._write_line("🔚 Session ended", "END")
            self.file_handle.close()

    def __del__(self) -> None:
        """Ensure file is closed on deletion."""
        try:
            self.close()
        except Exception:
            pass  # Ignore errors during cleanup
