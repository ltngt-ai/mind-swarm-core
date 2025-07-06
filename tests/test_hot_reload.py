"""
Tests for hot reload system.
"""

import asyncio
import tempfile
import time
from pathlib import Path
from unittest.mock import Mock

import pytest

from mind_swarm.runtime.hot_reload import (
    ChangeType,
    ComponentChange,
    ComponentReloadManager,
    HotReloader,
    RuntimeWatcher,
    create_hot_reload_system,
)
from mind_swarm.runtime.loader import RuntimeLoader


class TestComponentChange:
    """Test ComponentChange dataclass."""

    def test_component_change_creation(self):
        """Test creating a ComponentChange."""
        change = ComponentChange(
            component_type="agent",
            component_id="test-agent",
            file_path=Path("/test/agent.yaml"),
            change_type=ChangeType.MODIFIED,
            timestamp=time.time(),
        )

        assert change.component_type == "agent"
        assert change.component_id == "test-agent"
        assert change.change_type == ChangeType.MODIFIED
        assert isinstance(change.timestamp, float)


class TestRuntimeWatcher:
    """Test RuntimeWatcher file system handler."""

    @pytest.fixture
    def temp_runtime(self):
        """Create temporary runtime directory."""
        with tempfile.TemporaryDirectory() as temp_dir:
            runtime_path = Path(temp_dir) / "runtime"
            runtime_path.mkdir()

            # Create agents directory
            agents_dir = runtime_path / "agents"
            agents_dir.mkdir()

            yield runtime_path

    def test_watcher_initialization(self, temp_runtime):
        """Test RuntimeWatcher initialization."""
        callback = Mock()
        watcher = RuntimeWatcher(temp_runtime, callback)

        assert watcher.runtime_path == temp_runtime
        assert watcher.callback == callback
        assert watcher.debounce_delay == 0.5
        assert len(watcher.component_dirs) == 4

    def test_get_component_info(self, temp_runtime):
        """Test component info extraction from file paths."""
        callback = Mock()
        watcher = RuntimeWatcher(temp_runtime, callback)

        # Test valid agent path
        agent_path = temp_runtime / "agent_types" / "test-agent.yaml"
        result = watcher._get_component_info(agent_path)
        assert result == ("agent_type", "test-agent")

        # Test valid tool path
        tool_path = temp_runtime / "tools" / "my-tool.yaml"
        result = watcher._get_component_info(tool_path)
        assert result == ("tool", "my-tool")

        # Test invalid path (outside runtime)
        invalid_path = Path("/other/path/agent.yaml")
        result = watcher._get_component_info(invalid_path)
        assert result is None

        # Test invalid component type
        invalid_type_path = temp_runtime / "invalid" / "test.yaml"
        result = watcher._get_component_info(invalid_type_path)
        assert result is None


class TestHotReloader:
    """Test HotReloader manager."""

    @pytest.fixture
    def temp_runtime(self):
        """Create temporary runtime directory."""
        with tempfile.TemporaryDirectory() as temp_dir:
            runtime_path = Path(temp_dir) / "runtime"
            runtime_path.mkdir()

            # Create component directories
            for comp_type in ["agents", "tools", "templates", "knowledge_packs"]:
                (runtime_path / comp_type).mkdir()

            yield runtime_path

    def test_hot_reloader_initialization(self, temp_runtime):
        """Test HotReloader initialization."""
        reloader = HotReloader([temp_runtime])

        assert len(reloader.runtime_paths) == 1
        assert reloader.runtime_paths[0] == temp_runtime
        assert not reloader.is_watching
        assert len(reloader.reload_callbacks) == 0

    def test_add_reload_callback(self, temp_runtime):
        """Test adding reload callbacks."""
        reloader = HotReloader([temp_runtime])
        callback = Mock()

        reloader.add_reload_callback(callback)

        assert len(reloader.reload_callbacks) == 1
        assert reloader.reload_callbacks[0] == callback

    def test_start_stop_watching(self, temp_runtime):
        """Test starting and stopping file watching."""
        reloader = HotReloader([temp_runtime])

        # Start watching
        reloader.start_watching()
        assert reloader.is_watching
        assert len(reloader.observers) == 1
        assert len(reloader.watchers) == 1

        # Stop watching
        reloader.stop_watching()
        assert not reloader.is_watching
        assert len(reloader.observers) == 0  # type: ignore[unreachable]
        assert len(reloader.watchers) == 0

    def test_context_manager(self, temp_runtime):
        """Test HotReloader as context manager."""
        reloader = HotReloader([temp_runtime])

        with reloader:
            assert reloader.is_watching

        assert not reloader.is_watching

    def test_nonexistent_path_warning(self, temp_runtime):
        """Test handling of nonexistent runtime paths."""
        nonexistent = temp_runtime / "nonexistent"
        reloader = HotReloader([nonexistent])

        # Should not raise error, just log warning
        reloader.start_watching()
        assert len(reloader.observers) == 0

        reloader.stop_watching()


class TestComponentReloadManager:
    """Test ComponentReloadManager."""

    @pytest.fixture
    def mock_loader(self):
        """Create mock RuntimeLoader."""
        loader = Mock()
        loader.loaded_components = {}
        loader.load_agents = Mock(return_value={})
        loader.load_tools = Mock(return_value={})
        loader.load_templates = Mock(return_value={})
        loader.load_knowledge = Mock(return_value={})
        return loader

    def test_reload_manager_initialization(self, mock_loader):
        """Test ComponentReloadManager initialization."""
        manager = ComponentReloadManager(mock_loader)

        assert manager.runtime_loader == mock_loader
        assert len(manager.reload_strategies) == 6  # Including aliases
        assert "agent" in manager.reload_strategies
        assert "agent_type" in manager.reload_strategies  # Alias for agent
        assert "tool" in manager.reload_strategies
        assert "template" in manager.reload_strategies
        assert "knowledge" in manager.reload_strategies
        assert "knowledge_pack" in manager.reload_strategies  # Alias for knowledge

    def test_reload_agent(self, mock_loader):
        """Test agent reloading."""
        manager = ComponentReloadManager(mock_loader)

        # Mock agent data
        mock_agent_comp = Mock()
        mock_agent_comp.data = {
            "display_name": "Test Agent",
            "agent_type": "test",
            "static_template": "static/agents/test.j2",
        }
        mock_loader.load_agent_types.return_value = {"test-agent": mock_agent_comp}

        # Create change
        change = ComponentChange(
            component_type="agent",
            component_id="test-agent",
            file_path=Path("/test/agent.yaml"),
            change_type=ChangeType.MODIFIED,
            timestamp=time.time(),
        )

        # Test reload
        manager.reload_component(change)

        # Should have called load_agent_types
        mock_loader.load_agent_types.assert_called_once()

    def test_reload_tool(self, mock_loader):
        """Test tool reloading."""
        manager = ComponentReloadManager(mock_loader)

        change = ComponentChange(
            component_type="tool",
            component_id="test-tool",
            file_path=Path("/test/tool.yaml"),
            change_type=ChangeType.MODIFIED,
            timestamp=time.time(),
        )

        manager.reload_component(change)

        mock_loader.load_tools.assert_called_once()

    def test_unload_component(self, mock_loader):
        """Test component unloading on deletion."""
        manager = ComponentReloadManager(mock_loader)

        # Add component to loaded components
        mock_loader.loaded_components["agent:test-agent"] = Mock()

        change = ComponentChange(
            component_type="agent",
            component_id="test-agent",
            file_path=Path("/test/agent.yaml"),
            change_type=ChangeType.DELETED,
            timestamp=time.time(),
        )

        manager.reload_component(change)

        # Should have removed from loaded components
        assert "agent:test-agent" not in mock_loader.loaded_components

    def test_unknown_component_type(self, mock_loader):
        """Test handling of unknown component type."""
        manager = ComponentReloadManager(mock_loader)

        change = ComponentChange(
            component_type="unknown",
            component_id="test-unknown",
            file_path=Path("/test/unknown.yaml"),
            change_type=ChangeType.MODIFIED,
            timestamp=time.time(),
        )

        # Should not raise error, just log warning
        manager.reload_component(change)


class TestCreateHotReloadSystem:
    """Test hot reload system factory function."""

    @pytest.fixture
    def temp_runtime(self):
        """Create temporary runtime directory."""
        with tempfile.TemporaryDirectory() as temp_dir:
            runtime_path = Path(temp_dir) / "runtime"
            runtime_path.mkdir()

            # Create component directories
            for comp_type in ["agents", "tools", "templates", "knowledge_packs"]:
                (runtime_path / comp_type).mkdir()

            yield runtime_path

    def test_create_hot_reload_system(self, temp_runtime):
        """Test creating complete hot reload system."""
        loader = RuntimeLoader([temp_runtime])

        hot_reloader = create_hot_reload_system(loader)

        assert isinstance(hot_reloader, HotReloader)
        assert len(hot_reloader.reload_callbacks) == 1
        assert len(hot_reloader.runtime_paths) == 1
        assert hot_reloader.runtime_paths[0] == temp_runtime


@pytest.mark.asyncio
class TestHotReloadIntegration:
    """Integration tests for hot reload system."""

    async def test_end_to_end_hot_reload(self):
        """Test complete hot reload flow."""
        with tempfile.TemporaryDirectory() as temp_dir:
            runtime_path = Path(temp_dir) / "runtime"
            runtime_path.mkdir()

            # Create agent_types directory and schema
            agent_types_dir = runtime_path / "agent_types"
            agent_types_dir.mkdir()

            schema_content = """
schema_version: "1.0.0"
component_type: "agent_type"
definition:
  type: object
  required: ["id", "agent_type", "display_name", "tool_sets"]
  properties:
    id: {type: string}
    agent_type: {type: string}
    display_name: {type: string}
    tool_sets: {type: array, items: {type: string}}
"""

            with open(agent_types_dir / "schema.yaml", "w") as f:
                f.write(schema_content)

            # Create runtime loader
            loader = RuntimeLoader([runtime_path])

            # Track reload events
            reload_events = []

            def track_reloads(change):
                reload_events.append(change)

            # Enable hot reload
            hot_reloader = loader.enable_hot_reload()
            hot_reloader.add_reload_callback(track_reloads)

            # Create test agent
            agent_content = """
id: "test-agent"
agent_type: "test"
display_name: "Test Agent"
tool_sets: ["communication"]
"""

            agent_path = agent_types_dir / "test-agent.yaml"
            with open(agent_path, "w") as f:
                f.write(agent_content)

            # Wait for file system event
            await asyncio.sleep(1.0)

            # Check that reload event was triggered
            assert len(reload_events) > 0
            assert reload_events[-1].component_type == "agent_type"
            assert reload_events[-1].component_id == "test-agent"

            # Clean up
            loader.disable_hot_reload()


class TestRuntimeLoaderHotReload:
    """Test RuntimeLoader hot reload integration."""

    @pytest.fixture
    def temp_runtime(self):
        """Create temporary runtime directory."""
        with tempfile.TemporaryDirectory() as temp_dir:
            runtime_path = Path(temp_dir) / "runtime"
            runtime_path.mkdir()
            yield runtime_path

    def test_enable_hot_reload(self, temp_runtime):
        """Test enabling hot reload on RuntimeLoader."""
        loader = RuntimeLoader([temp_runtime])

        assert not loader.is_hot_reload_enabled()

        hot_reloader = loader.enable_hot_reload()

        assert loader.is_hot_reload_enabled()
        assert isinstance(hot_reloader, HotReloader)
        assert loader._hot_reloader == hot_reloader

        # Clean up
        loader.disable_hot_reload()

    def test_disable_hot_reload(self, temp_runtime):
        """Test disabling hot reload on RuntimeLoader."""
        loader = RuntimeLoader([temp_runtime])

        loader.enable_hot_reload()
        assert loader.is_hot_reload_enabled()

        loader.disable_hot_reload()
        assert not loader.is_hot_reload_enabled()
        assert loader._hot_reloader is None

    def test_enable_hot_reload_twice(self, temp_runtime):
        """Test enabling hot reload when already enabled."""
        loader = RuntimeLoader([temp_runtime])

        hot_reloader1 = loader.enable_hot_reload()
        hot_reloader2 = loader.enable_hot_reload()

        # Should return same instance
        assert hot_reloader1 == hot_reloader2

        # Clean up
        loader.disable_hot_reload()

    def test_disable_hot_reload_when_not_enabled(self, temp_runtime):
        """Test disabling hot reload when not enabled."""
        loader = RuntimeLoader([temp_runtime])

        # Should not raise error
        loader.disable_hot_reload()
        assert not loader.is_hot_reload_enabled()
