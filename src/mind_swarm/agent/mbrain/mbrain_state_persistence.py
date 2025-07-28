"""M-Brain state persistence system.

This module handles saving and loading M-Brain state to/from the agent home directory
for sleep/wake cycles and long-term persistence.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class SerializedMBrainState(BaseModel):
    """Serializable representation of M-Brain state for persistence."""

    # Basic agent info
    agent_id: str
    agent_email: str | None = None
    model_name: str | None = None
    context_length: int | None = None

    # Core state components
    task_list_data: dict[str, Any] = Field(default_factory=dict)
    knowledge_state: dict[str, Any] = Field(default_factory=dict)
    execution_state: dict[str, Any] = Field(default_factory=dict)
    shared_memory: dict[str, Any] = Field(default_factory=dict)
    # Notepad is now persisted separately in notepad.json
    # notepad_data: dict[str, Any] = Field(default_factory=dict)

    # Memory and ROM
    shared_rom: dict[str, Any] = Field(default_factory=dict)
    brain_memory: dict[str, Any] = Field(default_factory=dict)
    curated_memories: dict[str, Any] = Field(default_factory=dict)

    # Execution flow
    transitions: list[dict[str, Any]] = Field(default_factory=list)
    current_state: dict[str, Any] = Field(default_factory=dict)

    # Memory system state
    memory_budget: dict[str, Any] = Field(default_factory=dict)
    hierarchical_memory_data: dict[str, Any] = Field(default_factory=dict)

    # Metadata
    saved_at: datetime = Field(default_factory=datetime.utcnow)
    version: str = "1.0"
    starting_brain: str | None = None

    # Behavioral test context (if agent is under test)
    behavioral_test_context: dict[str, Any] | None = None

    # Agent context for tool access (template_vars, user info, etc.)
    agent_context: dict[str, Any] = Field(default_factory=dict)

    class Config:
        """Pydantic configuration."""

        json_encoders = {datetime: lambda v: v.isoformat()}


class MBrainStatePersistence:
    """Handles M-Brain state persistence operations."""

    def __init__(self, agent_home_path: str):
        """Initialize persistence manager.

        Args:
            agent_home_path: Path to agent's home directory
        """
        self.agent_home_path = Path(agent_home_path)
        self.state_file = self.agent_home_path / "state.json"
        self.backup_file = self.agent_home_path / "state.backup.json"

        # Ensure agent home exists
        self.agent_home_path.mkdir(parents=True, exist_ok=True)

    async def save_state(self, mbrain_state: Any) -> bool:
        """Save M-Brain state to persistent storage.

        Args:
            mbrain_state: MBrainState instance to save

        Returns:
            True if save was successful, False otherwise
        """
        try:
            # Convert MBrainState to serializable format
            serialized = await self._serialize_mbrain_state(mbrain_state)

            # Create backup of existing state if it exists
            if self.state_file.exists():
                self.state_file.rename(self.backup_file)

            # Write new state using Pydantic's model_dump_json method to handle datetime serialization
            with open(self.state_file, "w") as f:
                f.write(serialized.model_dump_json(indent=2))

            # Save notepad separately to notepad.json
            from .notepad_persistence import NotepadPersistence

            notepad_persistence = NotepadPersistence(self.agent_home_path)
            notepad_persistence.save_notepad(mbrain_state.notepad)

            logger.info(f"Saved M-Brain state to {self.state_file}")
            return True

        except Exception as e:
            logger.error(f"Failed to save M-Brain state: {e}")

            # Restore backup if save failed
            if self.backup_file.exists() and not self.state_file.exists():
                self.backup_file.rename(self.state_file)

            return False

    async def load_state(self) -> SerializedMBrainState | None:
        """Load M-Brain state from persistent storage.

        Returns:
            SerializedMBrainState if found, None if no saved state exists
        """
        try:
            if not self.state_file.exists():
                logger.debug(f"No saved state found at {self.state_file}")
                return None

            with open(self.state_file) as f:
                data = json.load(f)

            serialized = SerializedMBrainState(**data)
            logger.info(f"Loaded M-Brain state from {self.state_file}")
            return serialized

        except Exception as e:
            logger.error(f"Failed to load M-Brain state: {e}")

            # Try backup file
            if self.backup_file.exists():
                try:
                    with open(self.backup_file) as f:
                        data = json.load(f)

                    serialized = SerializedMBrainState(**data)
                    logger.warning(
                        f"Loaded M-Brain state from backup: {self.backup_file}"
                    )
                    return serialized

                except Exception as backup_e:
                    logger.error(f"Failed to load backup state: {backup_e}")

            return None

    async def state_exists(self) -> bool:
        """Check if saved state exists.

        Returns:
            True if saved state file exists, False otherwise
        """
        return self.state_file.exists() or self.backup_file.exists()

    async def delete_state(self) -> bool:
        """Delete saved state files.

        Returns:
            True if deletion was successful, False otherwise
        """
        try:
            deleted_any = False

            if self.state_file.exists():
                self.state_file.unlink()
                deleted_any = True

            if self.backup_file.exists():
                self.backup_file.unlink()
                deleted_any = True

            if deleted_any:
                logger.info(f"Deleted M-Brain state files from {self.agent_home_path}")

            return True

        except Exception as e:
            logger.error(f"Failed to delete M-Brain state: {e}")
            return False

    async def _serialize_mbrain_state(self, mbrain_state: Any) -> SerializedMBrainState:
        """Convert MBrainState to serializable format.

        Args:
            mbrain_state: MBrainState instance

        Returns:
            SerializedMBrainState instance
        """
        try:
            # Task list serialization
            task_list_data = {}
            if hasattr(mbrain_state.task_list, "to_dict"):
                task_list_data = mbrain_state.task_list.to_dict()
            elif hasattr(mbrain_state.task_list, "__dict__"):
                task_list_data = {
                    k: v
                    for k, v in mbrain_state.task_list.__dict__.items()
                    if not k.startswith("_") and not callable(v)
                }

            # Knowledge state serialization
            knowledge_state = {}
            if hasattr(mbrain_state.knowledge, "__dict__"):
                knowledge_dict = mbrain_state.knowledge.__dict__.copy()
                # Convert sets to lists for JSON serialization
                for key, value in knowledge_dict.items():
                    if isinstance(value, set):
                        knowledge_dict[key] = list(value)
                    elif hasattr(value, "__dict__"):
                        # Serialize complex objects
                        knowledge_dict[key] = self._serialize_object(value)
                knowledge_state = knowledge_dict

            # Execution state serialization
            execution_state = {}
            if hasattr(mbrain_state.execution, "__dict__"):
                exec_dict = mbrain_state.execution.__dict__.copy()
                # Handle datetime objects and other non-JSON types
                execution_state = self._serialize_object(exec_dict)

            # Shared memory serialization
            shared_memory = {}
            if hasattr(mbrain_state.shared, "_data"):
                shared_memory = self._serialize_object(mbrain_state.shared._data)

            # Notepad is now persisted separately in notepad.json
            # Skip notepad serialization here

            # Brain memory serialization
            brain_memory = {}
            if mbrain_state.brain_memory:
                for brain_name, memory_entry in mbrain_state.brain_memory.items():
                    brain_memory[brain_name] = self._serialize_object(
                        memory_entry.__dict__
                    )

            # Curated memories serialization
            curated_memories = {}
            if mbrain_state.curated_memories:
                for brain_name, memory in mbrain_state.curated_memories.items():
                    if hasattr(memory, "__dict__"):
                        curated_memories[brain_name] = self._serialize_object(
                            memory.__dict__
                        )
                    else:
                        curated_memories[brain_name] = self._serialize_object(memory)

            # Transitions serialization
            transitions = []
            if mbrain_state.transitions:
                for transition in mbrain_state.transitions:
                    if hasattr(transition, "__dict__"):
                        transitions.append(self._serialize_object(transition.__dict__))
                    else:
                        transitions.append(self._serialize_object(transition))

            # Current state serialization
            current_state = {}
            if hasattr(mbrain_state.current_state, "__dict__"):
                current_state = self._serialize_object(
                    mbrain_state.current_state.__dict__
                )

            # Memory budget serialization
            memory_budget = {}
            if hasattr(mbrain_state.memory_budget, "__dict__"):
                memory_budget = self._serialize_object(
                    mbrain_state.memory_budget.__dict__
                )

            # Agent context serialization
            logger.info(f"Serializing agent_context: {mbrain_state.agent_context}")

            # Hierarchical memory serialization
            hierarchical_memory_data = {}
            if (
                hasattr(mbrain_state, "hierarchical_integration")
                and mbrain_state.hierarchical_integration
                and hasattr(mbrain_state.hierarchical_integration, "memory")
            ):
                # Save a snapshot of hierarchical memory state
                hierarchical_memory_data = {
                    "exists": True,
                    "last_saved": datetime.utcnow().isoformat(),
                }

            return SerializedMBrainState(
                agent_id=getattr(mbrain_state, "agent_id", "unknown"),
                agent_email=mbrain_state.agent_email,
                model_name=mbrain_state.model_name,
                context_length=mbrain_state.context_length,
                task_list_data=task_list_data,
                knowledge_state=knowledge_state,
                execution_state=execution_state,
                shared_memory=shared_memory,
                # notepad_data excluded - saved separately in notepad.json
                shared_rom=self._serialize_object(mbrain_state.shared_rom),
                brain_memory=brain_memory,
                curated_memories=curated_memories,
                transitions=transitions,
                current_state=current_state,
                memory_budget=memory_budget,
                hierarchical_memory_data=hierarchical_memory_data,
                starting_brain=getattr(mbrain_state, "starting_brain", None),
                behavioral_test_context=self._serialize_object(
                    getattr(mbrain_state, "behavioral_test_context", None)
                ),
                agent_context=self._serialize_object(mbrain_state.agent_context),
            )

        except Exception as e:
            logger.error(f"Failed to serialize M-Brain state: {e}")
            raise

    def _serialize_object(self, obj: Any) -> Any:
        """Recursively serialize an object to JSON-compatible format.

        Args:
            obj: Object to serialize

        Returns:
            JSON-compatible representation
        """
        if obj is None:
            return None
        elif isinstance(obj, (str, int, float, bool)):
            return obj
        elif isinstance(obj, datetime):
            return obj.isoformat()
        elif isinstance(obj, (list, tuple)):
            return [self._serialize_object(item) for item in obj]
        elif isinstance(obj, set):
            return list(obj)
        elif isinstance(obj, dict):
            return {key: self._serialize_object(value) for key, value in obj.items()}
        elif hasattr(obj, "__dict__"):
            # Handle objects with __dict__ (dataclasses, custom classes)
            return {
                key: self._serialize_object(value)
                for key, value in obj.__dict__.items()
                if not key.startswith("_") and not callable(value)
            }
        elif hasattr(obj, "value"):
            # Handle enums
            return obj.value
        else:
            # Fallback to string representation
            return str(obj)

    async def restore_mbrain_state(
        self, mbrain_state: Any, serialized: SerializedMBrainState
    ) -> bool:
        """Restore M-Brain state from serialized data.

        Args:
            mbrain_state: MBrainState instance to restore into
            serialized: SerializedMBrainState data to restore from

        Returns:
            True if restoration was successful, False otherwise
        """
        try:
            # Restore basic properties
            mbrain_state.agent_email = serialized.agent_email
            mbrain_state.model_name = serialized.model_name
            mbrain_state.context_length = serialized.context_length
            mbrain_state.starting_brain = serialized.starting_brain

            # Restore task list
            if serialized.task_list_data and hasattr(
                mbrain_state.task_list, "from_dict"
            ):
                mbrain_state.task_list.from_dict(serialized.task_list_data)
            elif serialized.task_list_data:
                self._restore_object_dict(
                    mbrain_state.task_list, serialized.task_list_data
                )

            # Restore knowledge state
            if serialized.knowledge_state:
                self._restore_object_dict(
                    mbrain_state.knowledge, serialized.knowledge_state
                )

            # Restore execution state
            if serialized.execution_state:
                self._restore_object_dict(
                    mbrain_state.execution, serialized.execution_state
                )

            # Restore shared memory
            if serialized.shared_memory and hasattr(mbrain_state.shared, "_data"):
                mbrain_state.shared._data = serialized.shared_memory.copy()

            # Notepad is now loaded separately from notepad.json
            # Load notepad from separate file
            try:
                from .notepad_persistence import NotepadPersistence

                notepad_persistence = NotepadPersistence(self.agent_home_path)
                notepad_persistence.load_notepad(mbrain_state.notepad)
            except Exception as e:
                logger.warning(f"Failed to load notepad from separate file: {e}")

            # Skip restoring shared ROM - it will be rebuilt by the executor
            # The ROM contains runtime data and should be regenerated on restore
            # to ensure it has the latest knowledge packs, tools, and configuration
            pass

            # Restore brain memory (this is more complex due to dataclass structure)
            if serialized.brain_memory:
                mbrain_state.brain_memory = {}
                for brain_name, memory_data in serialized.brain_memory.items():
                    # Create new brain memory entry
                    from mind_swarm.agent.mbrain.types import BrainMemoryEntry

                    entry = BrainMemoryEntry(
                        last_updated=datetime.fromisoformat(
                            memory_data.get(
                                "last_updated", datetime.utcnow().isoformat()
                            )
                        ),
                        entries=memory_data.get("entries", {}),
                    )
                    mbrain_state.brain_memory[brain_name] = entry

            # Restore transitions
            if serialized.transitions:
                mbrain_state.transitions = []
                for transition_data in serialized.transitions:
                    from mind_swarm.agent.mbrain.mbrain_state import BrainTransition

                    transition = BrainTransition(
                        from_brain=transition_data.get("from_brain", ""),
                        to_brain=transition_data.get("to_brain", ""),
                        reason=transition_data.get("reason", ""),
                        timestamp=datetime.fromisoformat(
                            transition_data.get(
                                "timestamp", datetime.utcnow().isoformat()
                            )
                        ),
                    )
                    mbrain_state.transitions.append(transition)

            # Restore current state
            if serialized.current_state:
                self._restore_object_dict(
                    mbrain_state.current_state, serialized.current_state
                )

            # Restore memory budget
            if serialized.memory_budget:
                self._restore_object_dict(
                    mbrain_state.memory_budget, serialized.memory_budget
                )

            # Restore behavioral test context
            if serialized.behavioral_test_context is not None:
                mbrain_state.behavioral_test_context = (
                    serialized.behavioral_test_context
                )
                logger.info(
                    f"Restored behavioral test context: {serialized.behavioral_test_context['test_id']}"
                )

            # Restore agent context
            if serialized.agent_context:
                logger.info(f"Restoring agent_context: {serialized.agent_context}")
                mbrain_state.agent_context = serialized.agent_context
                logger.info(
                    f"Restored agent context with keys: {list(serialized.agent_context.keys())}"
                )
            else:
                logger.info("No agent_context found in serialized data")

            logger.info(
                f"Successfully restored M-Brain state from {serialized.saved_at}"
            )
            return True

        except Exception as e:
            logger.error(f"Failed to restore M-Brain state: {e}")
            return False

    def _restore_object_dict(self, obj: Any, data: dict[str, Any]) -> None:
        """Restore object attributes from dictionary data.

        Args:
            obj: Object to restore attributes into
            data: Dictionary of attribute data
        """
        for key, value in data.items():
            if hasattr(obj, key):
                # Handle datetime strings
                if isinstance(value, str) and key.endswith(
                    ("_at", "_time", "timestamp")
                ):
                    try:
                        value = datetime.fromisoformat(value)
                    except (ValueError, TypeError):
                        pass

                setattr(obj, key, value)
