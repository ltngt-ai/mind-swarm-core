"""Notepad persistence for M-brain agents.

This module handles saving and loading the shared notepad to/from the agent's home directory.
The notepad is stored as notepad.json in the agent's home directory, allowing persistence
across agent restarts while keeping it separate from the main state.json.
"""

import json
from datetime import datetime
from pathlib import Path

from mind_swarm.agent.mbrain.shared_notepad import NotepadEntry, SharedNotepad
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class NotepadPersistence:
    """Handles notepad persistence to/from agent home directory."""

    def __init__(self, agent_home_path: Path):
        """Initialize notepad persistence.

        Args:
            agent_home_path: Path to the agent's home directory
        """
        self.agent_home_path = agent_home_path
        self.notepad_file = agent_home_path / "notepad.json"

    def save_notepad(self, notepad: SharedNotepad) -> None:
        """Save notepad to notepad.json in agent home directory.

        Args:
            notepad: The SharedNotepad instance to save
        """
        try:
            # Ensure home directory exists
            self.agent_home_path.mkdir(parents=True, exist_ok=True)

            # Convert notepad entries to serializable format
            notepad_data = {
                "entries": {},
                "entry_counter": notepad._entry_counter,
                "last_saved": datetime.now().isoformat(),
            }

            # Serialize each entry
            for entry_id, entry in notepad._entries.items():
                notepad_data["entries"][entry_id] = {  # type: ignore[index]
                    "id": entry.id,
                    "content": entry.content,
                    "author_brain": entry.author_brain,
                    "created_at": entry.created_at.isoformat(),
                    "updated_at": entry.updated_at.isoformat(),
                    "tags": entry.tags,
                    "references": entry.references,
                }

            # Write to file
            with open(self.notepad_file, "w") as f:
                json.dump(notepad_data, f, indent=2)

            logger.debug(
                f"Saved notepad with {len(notepad._entries)} entries to {self.notepad_file}"
            )

        except Exception as e:
            logger.error(f"Failed to save notepad to {self.notepad_file}: {e}")

    def load_notepad(self, notepad: SharedNotepad) -> None:
        """Load notepad from notepad.json in agent home directory.

        Args:
            notepad: The SharedNotepad instance to populate
        """
        if not self.notepad_file.exists():
            logger.debug(f"No notepad file found at {self.notepad_file}")
            return

        try:
            with open(self.notepad_file) as f:
                notepad_data = json.load(f)

            # Clear existing entries
            notepad._entries.clear()

            # Restore entry counter
            notepad._entry_counter = notepad_data.get("entry_counter", 0)

            # Restore entries
            for entry_id, entry_data in notepad_data.get("entries", {}).items():
                entry = NotepadEntry(
                    id=entry_data["id"],
                    content=entry_data["content"],
                    author_brain=entry_data["author_brain"],
                    created_at=datetime.fromisoformat(entry_data["created_at"]),
                    updated_at=datetime.fromisoformat(entry_data["updated_at"]),
                    tags=entry_data.get("tags", []),
                    references=entry_data.get("references", {}),
                )
                notepad._entries[entry_id] = entry

            logger.info(
                f"Loaded notepad with {len(notepad._entries)} entries from {self.notepad_file}"
            )

        except Exception as e:
            logger.error(f"Failed to load notepad from {self.notepad_file}: {e}")

    def get_recent_entries_for_context(
        self, notepad: SharedNotepad, limit: int = 5
    ) -> str:
        """Get recent notepad entries formatted for working memory context.

        Args:
            notepad: The SharedNotepad instance
            limit: Number of recent entries to include

        Returns:
            Formatted string of recent notepad entries
        """
        return notepad.to_context_string(limit=limit)
