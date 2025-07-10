"""
M-brain specific narrative logger.

Creates human-readable log files for M-brain agents that track
brain transitions, thoughts, and actions.
"""

import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, TextIO

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class MBrainNarrativeLogger:
    """Narrative logger specifically for M-brain agents."""
    
    def __init__(
        self, 
        agent_id: str,
        project_id: str,
        logs_to: str = "mbrain_agents"
    ):
        """
        Initialize M-brain narrative logger.
        
        Args:
            agent_id: The M-brain agent ID
            project_id: Project ID the agent belongs to
            logs_to: Subdirectory under logs/agents/ for this agent type
        """
        self.agent_id = agent_id
        self.project_id = project_id
        self.logs_to = logs_to
        
        # Determine log directory
        server_port = os.environ.get("MIND_SWARM_PORT", "8000")
        if server_port != "8000":
            base_log_dir = Path(os.getcwd()) / "logs" / f"agents_port{server_port}"
        else:
            base_log_dir = Path(os.getcwd()) / "logs" / "agents"
            
        # Create subdirectory for this agent type
        self.log_dir = base_log_dir / logs_to
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        # Create log file with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_file = self.log_dir / f"agent_{agent_id}_{timestamp}.narrative.log"
        
        # Open file handle
        self.file_handle: Optional[TextIO] = None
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
   Project: {self.project_id}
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
        
    def log_brain_activation(self, brain_name: str, transition: int, max_transitions: int) -> None:
        """Log when a brain is activated."""
        self._write_line(
            f"🧠 Activating {brain_name} brain (transition {transition}/{max_transitions})",
            "BRAIN"
        )
        
    def log_brain_thinking(self, brain_name: str, thought: str) -> None:
        """Log what a specific brain is thinking."""
        # Format long text to 80 columns
        import textwrap
        
        # First line with brain name
        self._write_line(f"[{brain_name.upper()}] Thinking:", "BRAIN")
        
        # Process thought text line by line to preserve formatting
        lines = thought.split('\n')
        for original_line in lines:
            if original_line.strip():  # Non-empty line
                # Wrap each line separately to preserve paragraph structure
                wrapped_lines = textwrap.wrap(original_line, width=77, initial_indent="   ", subsequent_indent="   ")
                for wrapped_line in wrapped_lines:
                    self._write_raw(wrapped_line + "\n")
            else:
                # Preserve empty lines
                self._write_raw("\n")
        
    def log_brain_transition(self, from_brain: str, to_brain: str) -> None:
        """Log brain transitions."""
        self._write_line(f"🔄 Transitioning: {from_brain} → {to_brain}", "TRANS")
        
    def log_tool_use(self, brain_name: str, tool_name: str, args: Dict[str, Any], result: Any) -> None:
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
            f"✅ COMPLETE: Status={status}, Transitions={transitions}",
            "DONE"
        )
        
    def close(self) -> None:
        """Close the log file."""
        if self.file_handle and not self.file_handle.closed:
            self._write_line("🔚 Session ended", "END")
            self.file_handle.close()
            
    def __del__(self) -> None:
        """Ensure file is closed on deletion."""
        try:
            self.close()
        except:
            pass  # Ignore errors during cleanup