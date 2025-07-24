"""Journal Viewer Backend Server

FastAPI server that provides API endpoints and WebSocket connections
for browsing and analyzing M-brain agent journals.
"""

import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

# Set up logging
logger = logging.getLogger(__name__)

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

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat() if v else None}


class JournalEntry(BaseModel):
    """Represents a single journal entry."""

    timestamp: datetime
    entry_type: str
    brain_name: str | None
    data: dict[str, Any]

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat() if v else None}
        # Increase recursion limit for deeply nested data
        json_schema_extra = {"max_depth": 20}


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

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat() if v else None}


class JournalService:
    """Service for reading and analyzing journal files."""

    def __init__(self, journal_dir: Path):
        self.journal_dir = journal_dir
        self.journal_cache: dict[str, list[dict[str, Any]]] = {}
        self.file_watchers: dict[str, asyncio.Task] = {}
        self.connected_clients: set[WebSocket] = set()
        self.observer: Observer | None = None
        self._start_file_watcher()

    def scan_journals(self) -> list[JournalFile]:
        """Scan agent home directories for all journal files."""
        journals: list[JournalFile] = []

        home_dir = Path.home()

        # List of possible subspace locations to scan
        subspace_locations = [
            # System subspaces
            home_dir / ".mind-swarm" / "subspaces",
            # User subspaces in various possible locations
            home_dir / "mind-swarm-test" / "subspaces",
            home_dir / "mind-swarm-demo" / "subspaces",
        ]

        # Also check for mind-swarm-* directories dynamically
        for path in home_dir.iterdir():
            if (
                path.is_dir()
                and path.name.startswith("mind-swarm-")
                and path.name != "mind-swarm-core"
            ):
                subspace_path = path / "subspaces"
                if subspace_path.exists() and subspace_path not in subspace_locations:
                    subspace_locations.append(subspace_path)

        # Scan all locations
        for subspaces_dir in subspace_locations:
            if not subspaces_dir.exists():
                continue

            logger.info(f"Scanning for journals in: {subspaces_dir}")

            for subspace_dir in subspaces_dir.iterdir():
                if not subspace_dir.is_dir():
                    continue

                homes_dir = subspace_dir / "home"
                if not homes_dir.exists():
                    continue

                for agent_home in homes_dir.iterdir():
                    if not agent_home.is_dir():
                        continue

                    agent_journals_dir = agent_home / "journals"
                    if not agent_journals_dir.exists():
                        continue

                    for journal_path in agent_journals_dir.glob("*.journal"):
                        # Parse filename: project_id_agent_id_session_id.journal
                        parts = journal_path.stem.split("_")
                        if len(parts) >= 3:
                            project_id = parts[0]
                            agent_id = parts[1]
                            session_id = "_".join(parts[2:])

                        # Read entries to get metadata and count
                        entries = self._read_journal_file(journal_path)
                        start_time = None
                        end_time = None
                        entry_count = 0

                        if (
                            entries
                            and entries[0].get("entry_type") == "hierarchical_journal"
                        ):
                            # For hierarchical journals, extract metadata directly from session fields
                            start_time = self._parse_timestamp(
                                entries[0].get("start_time", "")
                            )
                            end_time = self._parse_timestamp(
                                entries[0].get("end_time", "")
                            )

                            # Count actual entries: session metadata + all executions + transitions + summary
                            entry_count = 1  # session metadata
                            for execution in entries[0].get("executions", []):
                                entry_count += self._count_execution_entries(execution)
                            entry_count += len(entries[0].get("transitions", []))
                            if entries[0].get("end_time"):
                                entry_count += 1  # session end
                        elif entries:
                            # For old flat format
                            if "timestamp" in entries[0]:
                                start_time = self._parse_timestamp(
                                    entries[0]["timestamp"]
                                )
                            if "timestamp" in entries[-1]:
                                end_time = self._parse_timestamp(
                                    entries[-1]["timestamp"]
                                )
                            entry_count = len(entries)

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
                                entry_count=entry_count,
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
                        # Return the raw hierarchical data directly
                        journal_data["entry_type"] = "hierarchical_journal"
                        if "timestamp" not in journal_data:
                            journal_data["timestamp"] = journal_data.get(
                                "start_time", ""
                            )
                        if "brain_name" not in journal_data:
                            journal_data["brain_name"] = None
                        entries.append(journal_data)

                    except json.JSONDecodeError as e:
                        # Fall back to line-by-line parsing (old format)
                        logger.error(f"JSON decode error in {path}: {e}")
                        entries = self._parse_line_by_line(content)

        except FileNotFoundError:
            logger.error(f"Journal file not found: {path}")
        except PermissionError:
            logger.error(f"Permission denied reading journal file: {path}")
        except Exception as e:
            logger.error(f"Unexpected error reading journal file {path}: {e}")

        return entries

    def _parse_line_by_line(self, content: str) -> list[dict[str, Any]]:
        """Parse journal content line by line for old format."""
        entries = []
        for line in content.split("\n"):
            line = line.strip()
            if line:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    # Skip malformed lines
                    pass
        return entries

    def _flatten_hierarchical_journal(
        self, journal_data: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Convert hierarchical journal data to flat entry list."""
        flat_entries = []

        # Add session start entry
        if journal_data.get("start_time"):
            flat_entries.append(
                {
                    "timestamp": journal_data["start_time"],
                    "entry_type": "session_start",
                    "brain_name": None,
                    "data": {
                        "agent_type": journal_data.get("agent_type"),
                        "session_id": journal_data.get("session_id"),
                    },
                }
            )

        # Process executions
        for execution in journal_data.get("executions", []):
            flat_entries.extend(self._flatten_execution(execution))

        # Add brain transitions
        for transition in journal_data.get("transitions", []):
            flat_entries.append(
                {
                    "timestamp": transition.get("timestamp", ""),
                    "entry_type": "brain_transition",
                    "brain_name": transition.get("to_brain"),
                    "data": transition,
                }
            )

        # Add state changes
        for state_change in journal_data.get("state_changes", []):
            flat_entries.append(
                {
                    "timestamp": state_change.get("timestamp", ""),
                    "entry_type": "state_change",
                    "brain_name": state_change.get("brain_name"),
                    "data": state_change,
                }
            )

        # Add brain decisions
        for brain_decision in journal_data.get("brain_decisions", []):
            flat_entries.append(
                {
                    "timestamp": brain_decision.get("timestamp", ""),
                    "entry_type": "brain_decision",
                    "brain_name": brain_decision.get("brain_name"),
                    "data": brain_decision,
                }
            )

        # Add session end entry
        if journal_data.get("end_time"):
            flat_entries.append(
                {
                    "timestamp": journal_data["end_time"],
                    "entry_type": "session_end",
                    "brain_name": None,
                    "data": {
                        "total_duration_ms": journal_data.get("total_duration_ms")
                    },
                }
            )

        return flat_entries

    def _flatten_execution(self, execution: dict[str, Any]) -> list[dict[str, Any]]:
        """Flatten a single execution into entries."""
        entries = []

        # Module execution start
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

        # LLM calls
        for llm_call in execution.get("llm_calls", []):
            entries.append(
                {
                    "timestamp": llm_call.get("timestamp", ""),
                    "entry_type": "llm_call",
                    "brain_name": execution.get("brain_name"),
                    "data": llm_call,
                }
            )

        # Tool calls
        for tool_call in execution.get("tool_calls", []):
            entries.append(
                {
                    "timestamp": tool_call.get("timestamp", ""),
                    "entry_type": "tool_call",
                    "brain_name": execution.get("brain_name"),
                    "data": tool_call,
                }
            )

        # Sub-executions (recursive)
        for sub_execution in execution.get("sub_executions", []):
            entries.extend(self._flatten_execution(sub_execution))

        return entries

    def _count_execution_entries(self, execution: dict[str, Any]) -> int:
        """Count total entries in an execution (including sub-executions)."""
        count = 1  # The execution itself
        count += len(execution.get("llm_calls", []))
        count += len(execution.get("tool_calls", []))

        # Count sub-executions recursively
        for sub_execution in execution.get("sub_executions", []):
            count += self._count_execution_entries(sub_execution)

        return count

    def _parse_timestamp(self, timestamp_str: str) -> datetime:
        """Parse ISO format timestamp."""
        try:
            return datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
        except Exception:
            return datetime.now()

    async def watch_journal(self, file_path: str, websocket: WebSocket) -> None:
        """Watch a journal file for changes and send updates via WebSocket."""
        import time

        path = Path(file_path)
        last_mtime = path.stat().st_mtime if path.exists() else 0
        last_size = path.stat().st_size if path.exists() else 0
        debounce_time = 0.5  # 500ms debounce
        last_change_time = 0.0

        while True:
            try:
                await asyncio.sleep(0.1)  # Check more frequently

                if not path.exists():
                    continue

                current_mtime = path.stat().st_mtime
                current_size = path.stat().st_size
                current_time = time.time()

                # Check if file has changed and debounce period has passed
                if (current_mtime > last_mtime or current_size != last_size) and (
                    current_time - last_change_time
                ) > debounce_time:
                    # File has been modified, reload and send all entries
                    if file_path in self.journal_cache:
                        del self.journal_cache[file_path]

                    # Wait a bit more to ensure file write is complete
                    await asyncio.sleep(0.1)

                    try:
                        entries = self.read_journal(file_path)
                        await websocket.send_json(
                            {
                                "type": "initial_entries",
                                "entries": [
                                    e.model_dump(mode="json", round_trip=True)
                                    for e in entries
                                ],
                            }
                        )

                        last_mtime = current_mtime
                        last_size = current_size
                        last_change_time = current_time

                    except Exception as read_error:
                        logger.error(
                            f"Error reading journal during watch: {read_error}"
                        )
                        # Don't break the loop, try again next time
                        continue

            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.error(f"Error in watch_journal: {e}")
                # Send error to client if connection is still alive
                try:
                    await websocket.send_json(
                        {"type": "error", "message": f"File watching error: {str(e)}"}
                    )
                except Exception:
                    break

    def _start_file_watcher(self) -> None:
        """Start watching agent home directories for new journal files."""
        home_dir = Path.home()

        # List of all subspace locations to watch
        watch_locations = [
            # System subspaces
            home_dir
            / ".mind-swarm"
            / "subspaces",
        ]

        # Add user subspace directories dynamically
        for path in home_dir.iterdir():
            if (
                path.is_dir()
                and path.name.startswith("mind-swarm-")
                and path.name != "mind-swarm-core"
            ):
                subspace_path = path / "subspaces"
                if subspace_path.exists():
                    watch_locations.append(subspace_path)

        # Ensure at least the system directory exists
        system_subspaces = watch_locations[0]
        if not system_subspaces.exists():
            system_subspaces.mkdir(parents=True, exist_ok=True)

        class JournalFileHandler(FileSystemEventHandler):
            def __init__(self, service: "JournalService"):
                self.service = service

            def on_created(self, event: Any) -> None:
                if not event.is_directory and event.src_path.endswith(".journal"):
                    logger.info(f"New journal file created: {event.src_path}")
                    # Schedule notification in the event loop
                    try:
                        loop = asyncio.get_event_loop()
                        if loop.is_running():
                            loop.call_soon_threadsafe(
                                lambda: asyncio.create_task(
                                    self.service._notify_clients_of_change()
                                )
                            )
                    except RuntimeError:
                        pass  # No event loop running

            def on_modified(self, event: Any) -> None:
                if not event.is_directory and event.src_path.endswith(".journal"):
                    logger.info(f"Journal file modified: {event.src_path}")
                    # Clear from cache to force reload
                    if event.src_path in self.service.journal_cache:
                        del self.service.journal_cache[event.src_path]
                    # Schedule notification in the event loop
                    try:
                        loop = asyncio.get_event_loop()
                        if loop.is_running():
                            loop.call_soon_threadsafe(
                                lambda: asyncio.create_task(
                                    self.service._notify_clients_of_change()
                                )
                            )
                    except RuntimeError:
                        pass  # No event loop running

            def on_deleted(self, event: Any) -> None:
                if not event.is_directory and event.src_path.endswith(".journal"):
                    logger.info(f"Journal file deleted: {event.src_path}")
                    # Clear from cache
                    if event.src_path in self.service.journal_cache:
                        del self.service.journal_cache[event.src_path]
                    # Schedule notification in the event loop
                    try:
                        loop = asyncio.get_event_loop()
                        if loop.is_running():
                            loop.call_soon_threadsafe(
                                lambda: asyncio.create_task(
                                    self.service._notify_clients_of_change()
                                )
                            )
                    except RuntimeError:
                        pass  # No event loop running

        self.observer = Observer()

        # Schedule watchers for all locations
        for watch_dir in watch_locations:
            if watch_dir.exists():
                logger.info(f"Watching for journal changes in: {watch_dir}")
                self.observer.schedule(
                    JournalFileHandler(self), str(watch_dir), recursive=True
                )
            else:
                logger.warning(f"Skipping non-existent directory: {watch_dir}")

        self.observer.start()
        logger.info(f"Started file watcher for {len(watch_locations)} locations")

    async def _notify_clients_of_change(self) -> None:
        """Notify all connected clients of changes to journal files."""
        if not self.connected_clients:
            return

        try:
            # Get updated agent summaries
            agents = self.get_agent_summaries()
            message = {
                "type": "agents_updated",
                "data": [agent.model_dump(mode="json") for agent in agents],
            }

            # Send to all connected clients with better error handling
            disconnected_clients = set()
            for (
                client
            ) in (
                self.connected_clients.copy()
            ):  # Use copy to avoid modification during iteration
                try:
                    await asyncio.wait_for(client.send_json(message), timeout=5.0)
                except (WebSocketDisconnect, asyncio.TimeoutError):
                    disconnected_clients.add(client)
                except Exception as e:
                    logger.error(f"Error sending to client: {e}")
                    disconnected_clients.add(client)

            # Clean up disconnected clients
            self.connected_clients -= disconnected_clients

        except Exception as e:
            logger.error(f"Error in _notify_clients_of_change: {e}")

    def add_client(self, websocket: WebSocket) -> None:
        """Add a WebSocket client for notifications."""
        self.connected_clients.add(websocket)

    def remove_client(self, websocket: WebSocket) -> None:
        """Remove a WebSocket client."""
        self.connected_clients.discard(websocket)


# Initialize service - it now searches agent home directories automatically
# The journal_dir parameter is kept for backward compatibility but unused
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


@app.delete("/api/journal/{file_path:path}")  # type: ignore[misc]
async def delete_journal(file_path: str) -> dict[str, str]:
    """Delete a journal file and its summary."""
    try:
        path = Path(file_path)
        if not path.exists():
            raise HTTPException(status_code=404, detail="Journal file not found")

        # Delete the journal file
        path.unlink()

        # Delete the summary file if it exists
        summary_path = path.with_suffix(".summary.json")
        if summary_path.exists():
            summary_path.unlink()

        # Clear from cache if present
        if file_path in journal_service.journal_cache:
            del journal_service.journal_cache[file_path]

        return {"message": f"Deleted journal: {file_path}"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.websocket("/ws/journal/{file_path:path}")  # type: ignore[misc]
async def websocket_journal(websocket: WebSocket, file_path: str) -> None:
    """WebSocket endpoint for live journal updates."""
    await websocket.accept()

    try:
        # Decode the URL-encoded file path
        from urllib.parse import unquote

        decoded_path = unquote(file_path)

        # Debug logging
        logger.info(f"WebSocket connection for journal: {decoded_path}")

        # Clear cache to ensure fresh read
        if decoded_path in journal_service.journal_cache:
            del journal_service.journal_cache[decoded_path]
            logger.info("Cleared journal cache")

        # Send current entries first
        entries = journal_service.read_journal(decoded_path)

        # Debug: check if hierarchical journal has executions
        for entry in entries:
            if entry.entry_type == "hierarchical_journal":
                exec_count = len(entry.data.get("executions", []))
                logger.debug(
                    f"Backend found {exec_count} executions in hierarchical journal"
                )
                # Check sub-executions
                for idx, execution in enumerate(entry.data.get("executions", [])):
                    sub_exec_count = len(execution.get("sub_executions", []))
                    logger.debug(
                        f"  Execution {idx} ({execution.get('module_name')}) has {sub_exec_count} sub-executions"
                    )
                    # Check the actual sub-execution data being serialized
                    if idx == 0:  # First execution
                        serialized = entry.model_dump(mode="json", round_trip=True)
                        exec_data = serialized["data"]["executions"][0]
                        actual_sub_exec_count = len(exec_data.get("sub_executions", []))
                        logger.debug(
                            f"  After serialization: Execution 0 has {actual_sub_exec_count} sub-executions"
                        )
                        if actual_sub_exec_count != sub_exec_count:
                            logger.warning(
                                "  WARNING: Data truncated during serialization!"
                            )
        # Try sending raw data to see if Pydantic is truncating

        raw_entries = []
        for e in entries:
            if e.entry_type == "hierarchical_journal":
                # Send the raw data directly
                raw_entries.append(
                    {
                        "timestamp": e.timestamp.isoformat(),
                        "entry_type": e.entry_type,
                        "brain_name": e.brain_name,
                        "data": e.data,  # This should preserve all nested data
                    }
                )
            else:
                raw_entries.append(e.model_dump(mode="json", round_trip=True))

        await websocket.send_json(
            {
                "type": "initial_entries",
                "entries": raw_entries,
            }
        )

        # Watch for new entries
        await journal_service.watch_journal(decoded_path, websocket)

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
        await websocket.close()


@app.websocket("/ws/updates")  # type: ignore[misc]
async def websocket_updates(websocket: WebSocket) -> None:
    """WebSocket endpoint for real-time journal updates."""
    await websocket.accept()
    journal_service.add_client(websocket)

    try:
        # Send initial data
        agents = journal_service.get_agent_summaries()
        await websocket.send_json(
            {
                "type": "agents_updated",
                "data": [agent.model_dump(mode="json") for agent in agents],
            }
        )

        # Keep connection alive and handle disconnect
        while True:
            try:
                await websocket.receive_text()  # Keep connection alive
            except WebSocketDisconnect:
                break
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        journal_service.remove_client(websocket)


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
