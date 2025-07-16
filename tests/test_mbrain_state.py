"""Tests for M-brain state management."""

from datetime import datetime

from mind_swarm.agent.mbrain.mbrain_state import (
    ExecutionState,
    KnowledgeState,
    MBrainState,
    SharedMemory,
)
from mind_swarm.agent.mbrain.mbrain_task_list import TaskList, TaskStatus


class TestSharedMemory:
    """Test shared memory functionality."""

    def test_set_and_get(self):
        """Test setting and getting values."""
        memory = SharedMemory()

        memory.set("test_key", "test_value")
        assert memory.get("test_key") == "test_value"

        # Test default value
        assert memory.get("nonexistent", "default") == "default"

    def test_update(self):
        """Test updating multiple values."""
        memory = SharedMemory()

        data = {"key1": "value1", "key2": "value2"}
        memory.update(data)

        assert memory.get("key1") == "value1"
        assert memory.get("key2") == "value2"

    def test_clear(self):
        """Test clearing memory."""
        memory = SharedMemory()

        memory.set("test", "value")
        assert memory.get("test") == "value"

        memory.clear()
        assert memory.get("test") is None


class TestMBrainState:
    """Test M-brain state functionality."""

    def test_initialization(self):
        """Test state initialization."""
        state = MBrainState()

        assert isinstance(state.task_list, TaskList)
        assert isinstance(state.knowledge, KnowledgeState)
        assert isinstance(state.execution, ExecutionState)
        assert isinstance(state.shared, SharedMemory)
        assert state.brain_memory == {}
        assert state.transitions == []
        assert state.current_state.current_brain is None

    def test_brain_view_knowledge(self):
        """Test knowledge brain view."""
        state = MBrainState()

        view = state.get_brain_view("knowledge")

        assert "task_list" in view
        assert "shared" in view
        assert "knowledge" in view
        assert "working_memory" in view
        assert view["current_brain"] is None

    def test_brain_view_doer(self):
        """Test doer brain view."""
        state = MBrainState()

        view = state.get_brain_view("doer")

        assert "task_list" in view
        assert "shared" in view
        assert "execution" in view
        assert "relevant_knowledge" in view
        assert "working_memory" in view

    def test_get_brain_memory(self):
        """Test getting brain-specific memory."""
        state = MBrainState()

        # First access creates BrainMemoryEntry
        memory = state.get_brain_memory("test_brain")
        assert "entries" in memory
        assert "last_updated" in memory
        assert memory["entries"] == {}

        # Modify memory entries
        memory["entries"]["test"] = "value"

        # Subsequent access returns same dict
        memory2 = state.get_brain_memory("test_brain")
        assert memory2["entries"]["test"] == "value"

    def test_record_transition(self):
        """Test recording brain transitions."""
        state = MBrainState()

        state.record_transition("knowledge", "doer", "Knowledge complete")

        assert len(state.transitions) == 1
        transition = state.transitions[0]
        assert transition.from_brain == "knowledge"
        assert transition.to_brain == "doer"
        assert transition.reason == "Knowledge complete"
        assert state.current_state.current_brain == "doer"

    def test_add_tool_execution(self):
        """Test recording tool executions."""
        state = MBrainState()

        state.add_tool_execution(
            tool_name="test_tool",
            arguments={"arg1": "value1"},
            result="success",
            success=True,
            duration_ms=123.45,
        )

        assert len(state.execution.tools_executed) == 1
        execution = state.execution.tools_executed[0]
        assert execution["tool_name"] == "test_tool"
        assert execution["arguments"] == {"arg1": "value1"}
        assert execution["result"]["success"] is True
        assert execution["result"]["result"] == "success"
        assert execution["result"]["error"] is None
        assert execution["result"]["duration_ms"] == 123.45
        assert isinstance(execution["timestamp"], datetime)

    def test_add_knowledge_search(self):
        """Test recording knowledge searches."""
        state = MBrainState()

        # Create proper KnowledgeItem objects
        results = [
            {
                "source": "pack1",
                "content": "result1",
                "relevance_score": 0.9,
                "metadata": {"tag": "test"},
                "timestamp": datetime.now(),
            },
            {
                "source": "pack2",
                "content": "result2",
                "relevance_score": 0.8,
                "metadata": {"tag": "test2"},
                "timestamp": datetime.now(),
            },
        ]

        state.add_knowledge_search(
            search_type="semantic",
            query="test query",
            results=results,
        )

        assert len(state.knowledge.search_history) == 1
        search = state.knowledge.search_history[0]
        assert search["search_type"] == "semantic"
        assert search["query"] == "test query"
        assert search["results"] == results
        assert search["results_count"] == 2
        assert isinstance(search["timestamp"], datetime)

    def test_pack_expansion_tracking(self):
        """Test knowledge pack expansion tracking."""
        state = MBrainState()

        # Initially not expanded
        assert not state.is_pack_expanded("test_pack")

        # Mark as expanded
        state.mark_pack_expanded("test_pack")
        assert state.is_pack_expanded("test_pack")
        assert "test_pack" in state.knowledge.expanded_packs
