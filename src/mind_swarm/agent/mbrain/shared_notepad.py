"""Shared notepad/whiteboard for freeform brain-to-brain communication.

This provides an escape hatch when structured memory doesn't fit the task.
Brains can read/write/update notes without imposed structure.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class NotepadEntry:
    """A single entry in the shared notepad."""

    id: str
    content: str
    author_brain: str
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    tags: list[str] = field(default_factory=list)
    references: dict[str, Any] = field(
        default_factory=dict
    )  # Links to tasks, knowledge, etc.


class SharedNotepad:
    """Freeform notepad for brain-to-brain communication."""

    def __init__(self) -> None:
        self._entries: dict[str, NotepadEntry] = {}
        self._entry_counter = 0

    def write(
        self,
        content: str,
        author_brain: str,
        tags: list[str] | None = None,
        references: dict[str, Any] | None = None,
    ) -> str:
        """Write a new entry to the notepad.

        Args:
            content: The text content to write
            author_brain: Which brain is writing this
            tags: Optional tags for categorization
            references: Optional references to tasks, knowledge items, etc.

        Returns:
            The ID of the created entry
        """
        self._entry_counter += 1
        entry_id = f"note_{self._entry_counter:04d}"

        entry = NotepadEntry(
            id=entry_id,
            content=content,
            author_brain=author_brain,
            tags=tags or [],
            references=references or {},
        )

        self._entries[entry_id] = entry
        return entry_id

    def update(
        self,
        entry_id: str,
        content: str | None = None,
        append: bool = False,
        tags: list[str] | None = None,
        add_tags: list[str] | None = None,
        references: dict[str, Any] | None = None,
        add_references: dict[str, Any] | None = None,
    ) -> bool:
        """Update an existing entry.

        Args:
            entry_id: ID of the entry to update
            content: New content (replaces unless append=True)
            append: If True, append to existing content instead of replacing
            tags: Replace all tags
            add_tags: Add new tags to existing ones
            references: Replace all references
            add_references: Add new references to existing ones

        Returns:
            True if update succeeded, False if entry not found
        """
        if entry_id not in self._entries:
            return False

        entry = self._entries[entry_id]

        # Update content
        if content is not None:
            if append:
                entry.content += "\n" + content
            else:
                entry.content = content

        # Update tags
        if tags is not None:
            entry.tags = tags
        elif add_tags:
            entry.tags.extend(add_tags)
            entry.tags = list(set(entry.tags))  # Remove duplicates

        # Update references
        if references is not None:
            entry.references = references
        elif add_references:
            entry.references.update(add_references)

        entry.updated_at = datetime.now()
        return True

    def read(self, entry_id: str) -> NotepadEntry | None:
        """Read a specific entry."""
        return self._entries.get(entry_id)

    def search(
        self,
        tags: list[str] | None = None,
        author_brain: str | None = None,
        contains: str | None = None,
        limit: int = 10,
    ) -> list[NotepadEntry]:
        """Search entries by various criteria.

        Args:
            tags: Find entries with any of these tags
            author_brain: Filter by author
            contains: Find entries containing this text
            limit: Maximum results to return

        Returns:
            List of matching entries, newest first
        """
        matches = []

        for entry in self._entries.values():
            # Check author filter
            if author_brain and entry.author_brain != author_brain:
                continue

            # Check tag filter
            if tags and not any(tag in entry.tags for tag in tags):
                continue

            # Check content filter
            if contains and contains.lower() not in entry.content.lower():
                continue

            matches.append(entry)

        # Sort by updated_at, newest first
        matches.sort(key=lambda e: e.updated_at, reverse=True)

        return matches[:limit]

    def get_all(self, limit: int = 20) -> list[NotepadEntry]:
        """Get all entries, newest first."""
        entries = list(self._entries.values())
        entries.sort(key=lambda e: e.updated_at, reverse=True)
        return entries[:limit]

    def delete(self, entry_id: str) -> bool:
        """Delete an entry."""
        if entry_id in self._entries:
            del self._entries[entry_id]
            return True
        return False

    def clear(self) -> None:
        """Clear all entries."""
        self._entries.clear()
        self._entry_counter = 0

    def to_context_string(self, limit: int = 5) -> str:
        """Convert recent entries to a readable string for LLM context.

        Args:
            limit: Number of recent entries to include

        Returns:
            Formatted string of recent notepad entries
        """
        recent = self.get_all(limit=limit)

        if not recent:
            return "No entries yet."

        lines = []
        for entry in recent:
            lines.append(
                f"[{entry.id}] by {entry.author_brain} at {entry.updated_at.strftime('%H:%M:%S')}"
            )
            if entry.tags:
                lines.append(f"Tags: {', '.join(entry.tags)}")
            lines.append(entry.content)
            lines.append("")  # Empty line between entries

        return "\n".join(lines).strip()
