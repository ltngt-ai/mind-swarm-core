"""Journal Viewer Backend Server

FastAPI server that provides API endpoints and WebSocket connections
for browsing and analyzing M-brain agent journals.
"""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="M-Brain Journal Viewer")

# Enable CORS for the frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # React dev server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class JournalFile(BaseModel):
    """Represents a journal file."""

    project_id: str
    agent_id: str
    session_id: str
    file_path: str
    start_time: datetime | None
    end_time: datetime | None
    entry_count: int
    has_summary: bool


class JournalEntry(BaseModel):
    """Represents a single journal entry."""

    timestamp: datetime
    entry_type: str
    brain_name: str | None
    data: dict[str, Any]


class AgentSummary(BaseModel):
    """Summary of an agent's journal sessions."""

    project_id: str
    agent_id: str
    agent_email: str | None
    agent_type: str | None
    session_count: int
    total_entries: int
    last_active: datetime | None
    sessions: list[JournalFile]


class JournalService:
    """Service for reading and analyzing journal files."""

    def __init__(self, journal_dir: Path):
        self.journal_dir = journal_dir
        self.journal_cache: dict[str, list[dict[str, Any]]] = {}
        self.file_watchers: dict[str, asyncio.Task] = {}

    def scan_journals(self) -> list[JournalFile]:
        """Scan directory for all journal files."""
        journals: list[JournalFile] = []

        if not self.journal_dir.exists():
            return journals

        for journal_path in self.journal_dir.glob("*.journal"):
            # Parse filename: project_id_agent_id_session_id.journal
            parts = journal_path.stem.split("_")
            if len(parts) >= 3:
                project_id = parts[0]
                agent_id = parts[1]
                session_id = "_".join(parts[2:])

                # Read first and last entry for timestamps
                entries = self._read_journal_file(journal_path)
                start_time = None
                end_time = None
                if entries:
                    if "timestamp" in entries[0]:
                        start_time = self._parse_timestamp(entries[0]["timestamp"])
                    if "timestamp" in entries[-1]:
                        end_time = self._parse_timestamp(entries[-1]["timestamp"])

                # Check for summary file
                summary_path = journal_path.with_suffix(".summary.json")
                has_summary = summary_path.exists()

                journals.append(
                    JournalFile(
                        project_id=project_id,
                        agent_id=agent_id,
                        session_id=session_id,
                        file_path=str(journal_path),
                        start_time=start_time,
                        end_time=end_time,
                        entry_count=len(entries),
                        has_summary=has_summary,
                    )
                )

        return journals

    def get_agent_summaries(self) -> list[AgentSummary]:
        """Get summaries grouped by agent."""
        journals = self.scan_journals()

        # Group by agent
        agents: dict[str, list[JournalFile]] = {}
        for journal in journals:
            key = f"{journal.project_id}:{journal.agent_id}"
            if key not in agents:
                agents[key] = []
            agents[key].append(journal)

        # Create summaries
        summaries = []
        for key, sessions in agents.items():
            project_id, agent_id = key.split(":")

            # Get agent metadata from latest session
            agent_email = None
            agent_type = None
            if sessions:
                latest = max(sessions, key=lambda s: s.start_time or datetime.min)
                entries = self.read_journal(latest.file_path)
                for entry in entries:
                    if entry.entry_type == "session_metadata":
                        agent_email = entry.data.get("agent_email")
                        agent_type = entry.data.get("agent_type")
                        break

            total_entries = sum(s.entry_count for s in sessions)
            last_active = max(
                (s.end_time for s in sessions if s.end_time), default=None
            )

            summaries.append(
                AgentSummary(
                    project_id=project_id,
                    agent_id=agent_id,
                    agent_email=agent_email,
                    agent_type=agent_type,
                    session_count=len(sessions),
                    total_entries=total_entries,
                    last_active=last_active,
                    sessions=sorted(
                        sessions,
                        key=lambda s: s.start_time or datetime.min,
                        reverse=True,
                    ),
                )
            )

        return sorted(
            summaries, key=lambda s: s.last_active or datetime.min, reverse=True
        )

    def read_journal(self, file_path: str) -> list[JournalEntry]:
        """Read and parse a journal file."""
        path = Path(file_path)
        if not path.exists():
            raise ValueError(f"Journal file not found: {file_path}")

        if file_path in self.journal_cache:
            entries_data = self.journal_cache[file_path]
        else:
            entries_data = self._read_journal_file(path)
            self.journal_cache[file_path] = entries_data

        entries = []
        for data in entries_data:
            timestamp = self._parse_timestamp(data.get("timestamp", ""))
            entries.append(
                JournalEntry(
                    timestamp=timestamp,
                    entry_type=data.get("entry_type", "unknown"),
                    brain_name=data.get("brain_name"),
                    data=data,
                )
            )

        return entries

    def read_summary(self, journal_path: str) -> dict[str, Any] | None:
        """Read summary file if it exists."""
        path = Path(journal_path).with_suffix(".summary.json")
        if path.exists():
            with open(path) as f:
                data = json.load(f)
                return cast(dict[str, Any], data)
        return None

    def _read_journal_file(self, path: Path) -> list[dict[str, Any]]:
        """Read raw journal file."""
        entries = []
        try:
            with open(path) as f:
                content = f.read().strip()
                if content:
                    # Try to parse as single JSON object (hierarchical format)
                    try:
                        journal_data = json.loads(content)
                        # Convert hierarchical format to entry list for compatibility
                        entries = self._convert_hierarchical_to_entries(journal_data)
                    except json.JSONDecodeError:
                        # Fall back to line-by-line parsing (old format)
                        for line in content.split("\n"):
                            line = line.strip()
                            if line:
                                try:
                                    entries.append(json.loads(line))
                                except json.JSONDecodeError:
                                    # Skip malformed lines
                                    pass
        except Exception:
            # Return empty list on error
            pass
        return entries

    def _convert_hierarchical_to_entries(
        self, journal_data: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Convert hierarchical journal format to flat entry list."""
        entries = []

        # Add session metadata entry
        entries.append(
            {
                "timestamp": journal_data.get("start_time", ""),
                "entry_type": "session_metadata",
                "data": {
                    "agent_id": journal_data.get("agent_id"),
                    "project_id": journal_data.get("project_id"),
                    "agent_email": journal_data.get("agent_email"),
                    "agent_type": journal_data.get("agent_type"),
                    "brain_config": journal_data.get("brain_config", []),
                    "tool_sets": journal_data.get("tool_sets", []),
                    "knowledge_packs": journal_data.get("knowledge_packs", []),
                },
            }
        )

        # Convert module executions to entries
        for execution in journal_data.get("executions", []):
            # Add module start entry
            entries.append(
                {
                    "timestamp": execution.get("timestamp", ""),
                    "entry_type": "module_execution",
                    "brain_name": execution.get("brain_name"),
                    "data": {
                        "module_name": execution.get("module_name"),
                        "phase": "start",
                        "inputs": execution.get("inputs", {}),
                        "reasoning_summary": execution.get("reasoning_summary", ""),
                        "duration_ms": execution.get("duration_ms"),
                        "success": execution.get("success", True),
                    },
                }
            )

            # Add LLM call entries
            for llm_call in execution.get("llm_calls", []):
                # Convert field names to match frontend expectations
                llm_data = llm_call.copy()
                module_name = execution.get("module_name", "unknown")
                llm_data["module_context"] = module_name
                if "tokens" in llm_data:
                    llm_data["tokens_used"] = llm_data["tokens"]

                # Debug print (removed)

                entries.append(
                    {
                        "timestamp": llm_call.get(
                            "timestamp", execution.get("timestamp", "")
                        ),
                        "entry_type": "llm_call",
                        "brain_name": execution.get("brain_name"),
                        "data": llm_data,
                    }
                )

            # Add tool execution entries
            for tool_call in execution.get("tools_called", []):
                entries.append(
                    {
                        "timestamp": tool_call.get(
                            "timestamp", execution.get("timestamp", "")
                        ),
                        "entry_type": "tool_execution",
                        "brain_name": execution.get("brain_name"),
                        "data": tool_call,
                    }
                )

            # Add module end entry
            entries.append(
                {
                    "timestamp": execution.get("timestamp", ""),
                    "entry_type": "module_execution",
                    "brain_name": execution.get("brain_name"),
                    "data": {
                        "module_name": execution.get("module_name"),
                        "phase": "end",
                        "outputs": execution.get("outputs", {}),
                        "success": execution.get("success", True),
                    },
                }
            )

        # Add brain transition entries
        for transition in journal_data.get("transitions", []):
            entries.append(
                {
                    "timestamp": transition.get("timestamp", ""),
                    "entry_type": "brain_transition",
                    "data": transition,
                }
            )

        # Add session end entry
        if journal_data.get("end_time"):
            entries.append(
                {
                    "timestamp": journal_data.get("end_time"),
                    "entry_type": "session_end",
                    "data": journal_data.get("summary", {}),
                }
            )

        return entries

    def _parse_timestamp(self, timestamp_str: str) -> datetime:
        """Parse ISO format timestamp."""
        try:
            return datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
        except Exception:
            return datetime.now()

    async def watch_journal(self, file_path: str, websocket: WebSocket) -> None:
        """Watch a journal file for changes and send updates via WebSocket."""
        path = Path(file_path)
        last_size = path.stat().st_size if path.exists() else 0

        while True:
            try:
                await asyncio.sleep(1)  # Check every second

                if not path.exists():
                    continue

                current_size = path.stat().st_size
                if current_size > last_size:
                    # Read new entries
                    with open(path, "rb") as f:
                        f.seek(last_size)
                        new_content = f.read().decode("utf-8", errors="ignore")

                    # Parse new entries
                    for line in new_content.strip().split("\n"):
                        if line:
                            try:
                                entry_data = json.loads(line)
                                entry = JournalEntry(
                                    timestamp=self._parse_timestamp(
                                        entry_data.get("timestamp", "")
                                    ),
                                    entry_type=entry_data.get("entry_type", "unknown"),
                                    brain_name=entry_data.get("brain_name"),
                                    data=entry_data,
                                )
                                await websocket.send_json(
                                    {"type": "new_entry", "entry": entry.dict()}
                                )
                            except Exception:
                                pass

                    last_size = current_size

            except WebSocketDisconnect:
                break
            except Exception:
                # Continue on other errors
                pass


# Initialize service with default journal directory
journal_dir = Path.home() / ".mind-swarm" / "journals"
journal_service = JournalService(journal_dir)


@app.get("/api/agents")  # type: ignore[misc]
async def get_agents() -> list[AgentSummary]:
    """Get all agents with summaries."""
    return journal_service.get_agent_summaries()


@app.get("/api/journals")  # type: ignore[misc]
async def get_journals() -> list[JournalFile]:
    """Get all journal files."""
    return journal_service.scan_journals()


@app.get("/api/journal/{file_path:path}/entries")  # type: ignore[misc]
async def get_journal_entries(
    file_path: str,
    entry_type: str | None = None,
    brain_name: str | None = None,
    limit: int = 1000,
) -> list[JournalEntry]:
    """Get entries from a specific journal."""
    try:
        entries = journal_service.read_journal(file_path)

        # Filter by type if specified
        if entry_type:
            entries = [e for e in entries if e.entry_type == entry_type]

        # Filter by brain if specified
        if brain_name:
            entries = [e for e in entries if e.brain_name == brain_name]

        # Apply limit
        return entries[:limit]

    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@app.get("/api/journal/{file_path:path}/summary")  # type: ignore[misc]
async def get_journal_summary(file_path: str) -> dict[str, Any] | None:
    """Get summary for a journal if available."""
    return journal_service.read_summary(file_path)


@app.websocket("/ws/journal/{file_path:path}")  # type: ignore[misc]
async def websocket_journal(websocket: WebSocket, file_path: str) -> None:
    """WebSocket endpoint for live journal updates."""
    await websocket.accept()

    try:
        # Send current entries first
        entries = journal_service.read_journal(file_path)
        await websocket.send_json(
            {"type": "initial_entries", "entries": [e.dict() for e in entries]}
        )

        # Watch for new entries
        await journal_service.watch_journal(file_path, websocket)

    except WebSocketDisconnect:
        pass
    except Exception as e:
        await websocket.send_json({"type": "error", "message": str(e)})
        await websocket.close()


@app.get("/api/stats")  # type: ignore[misc]
async def get_stats() -> dict[str, Any]:
    """Get overall statistics."""
    journals = journal_service.scan_journals()
    agents = journal_service.get_agent_summaries()

    total_entries = sum(j.entry_count for j in journals)
    total_sessions = len(journals)
    total_agents = len(agents)

    return {
        "total_agents": total_agents,
        "total_sessions": total_sessions,
        "total_entries": total_entries,
        "journal_directory": str(journal_service.journal_dir),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8001)
