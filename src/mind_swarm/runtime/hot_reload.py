"""
Hot reload system for runtime components.

This module provides file system watching and automatic reloading
of runtime components when they change on disk.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class ChangeType(Enum):
    """Types of file system changes."""

    CREATED = "created"
    MODIFIED = "modified"
    DELETED = "deleted"


@dataclass
class ComponentChange:
    """Represents a change to a runtime component."""

    component_type: str  # agent, tool, template, etc.
    component_id: str
    file_path: Path
    change_type: ChangeType
    timestamp: float


class RuntimeWatcher(FileSystemEventHandler):
    """File system event handler for runtime components."""

    def __init__(self, runtime_path: Path, callback: Callable[[ComponentChange], None]):
        """
        Initialize runtime watcher.

        Args:
            runtime_path: Path to runtime repository
            callback: Function to call when changes are detected
        """
        self.runtime_path = Path(runtime_path)
        self.callback = callback
        self.debounce_delay = 0.5  # 500ms debounce
        self.pending_changes: dict[str, ComponentChange] = {}
        self.debounce_timer: threading.Timer | None = None

        # Component type directories to watch
        self.component_dirs = {
            "agent_types": self.runtime_path / "agent_types",
            "tools": self.runtime_path / "tools",
            "templates": self.runtime_path / "templates",
            "knowledge": self.runtime_path / "knowledge",
        }

        logger.info(f"Runtime watcher initialized for {runtime_path}")

    def on_modified(self, event: FileSystemEvent) -> None:
        """Handle file modification events."""
        if event.is_directory:
            return

        src_path = (
            event.src_path.decode()
            if isinstance(event.src_path, bytes)
            else event.src_path
        )
        self._handle_change(Path(src_path), ChangeType.MODIFIED)

    def on_created(self, event: FileSystemEvent) -> None:
        """Handle file creation events."""
        if event.is_directory:
            return

        src_path = (
            event.src_path.decode()
            if isinstance(event.src_path, bytes)
            else event.src_path
        )
        self._handle_change(Path(src_path), ChangeType.CREATED)

    def on_deleted(self, event: FileSystemEvent) -> None:
        """Handle file deletion events."""
        if event.is_directory:
            return

        src_path = (
            event.src_path.decode()
            if isinstance(event.src_path, bytes)
            else event.src_path
        )
        self._handle_change(Path(src_path), ChangeType.DELETED)

    def _handle_change(self, file_path: Path, change_type: ChangeType) -> None:
        """Handle a file system change with debouncing."""
        # Process YAML, Python, and Jinja2 template files
        if file_path.suffix not in [".yaml", ".yml", ".py", ".j2"]:
            return

        # Skip schema files and __init__ files
        if file_path.name in ["schema.yaml", "schema.yml", "__init__.py"]:
            return

        # Determine component type and ID
        component_info = self._get_component_info(file_path)
        if not component_info:
            return

        component_type, component_id = component_info

        # For Python files in tools directory, ensure we treat them as tool changes
        if file_path.suffix == ".py" and component_type == "tool":
            logger.debug(f"Detected Python tool change: {component_id}.py")

        # Create change object
        change = ComponentChange(
            component_type=component_type,
            component_id=component_id,
            file_path=file_path,
            change_type=change_type,
            timestamp=time.time(),
        )

        # Use file path as key for debouncing
        change_key = str(file_path)
        self.pending_changes[change_key] = change

        # Reset debounce timer
        if self.debounce_timer:
            self.debounce_timer.cancel()

        self.debounce_timer = threading.Timer(
            self.debounce_delay, self._process_pending_changes
        )
        self.debounce_timer.start()

        logger.debug(f"Detected {change_type.value}: {component_type}/{component_id}")

    def _get_component_info(self, file_path: Path) -> tuple[str, str] | None:
        """
        Extract component type and ID from file path.

        Returns:
            Tuple of (component_type, component_id) or None
        """
        try:
            # Make path relative to runtime directory
            rel_path = file_path.relative_to(self.runtime_path)
            parts = rel_path.parts

            if len(parts) < 2:
                return None

            # First part should be component type directory
            component_type = parts[0]
            if component_type not in self.component_dirs:
                return None

            # Component ID is filename without extension
            component_id = file_path.stem

            # For tools in subdirectories (e.g., tools/communication/send_mail.py)
            # We still want the component_id to be just "send_mail"
            # The component_type should still be "tool" (singular)

            return component_type.rstrip("s"), component_id  # Remove plural from type

        except ValueError:
            # Path is not relative to runtime directory
            return None

    def _process_pending_changes(self) -> None:
        """Process all pending changes after debounce delay."""
        if not self.pending_changes:
            return

        changes = list(self.pending_changes.values())
        self.pending_changes.clear()

        logger.info(f"Processing {len(changes)} pending changes")

        for change in changes:
            try:
                logger.info(
                    f"Processing change: {change.component_type}/{change.component_id} - {change.change_type.value}"
                )
                self.callback(change)
            except Exception as e:
                logger.error(f"Error processing change {change}: {e}")


class HotReloader:
    """
    Hot reload manager for runtime components.

    Watches runtime repository for changes and triggers reloads.
    """

    def __init__(self, runtime_paths: list[Path]):
        """
        Initialize hot reloader.

        Args:
            runtime_paths: List of runtime repository paths to watch
        """
        self.runtime_paths = [Path(p) for p in runtime_paths]
        self.observers: list[Any] = []  # Using Any to avoid type alias issue
        self.watchers: list[RuntimeWatcher] = []
        self.reload_callbacks: list[Callable[[ComponentChange], None]] = []
        self.is_watching = False

        logger.info(f"Hot reloader initialized for {len(runtime_paths)} paths")

    def add_reload_callback(self, callback: Callable[[ComponentChange], None]) -> None:
        """
        Add a callback to be called when components change.

        Args:
            callback: Function that takes a ComponentChange
        """
        self.reload_callbacks.append(callback)
        callback_name = getattr(callback, "__name__", str(callback))
        logger.debug(f"Added reload callback: {callback_name}")

    def start_watching(self) -> None:
        """Start watching runtime paths for changes."""
        if self.is_watching:
            logger.warning("Hot reloader is already watching")
            return

        for runtime_path in self.runtime_paths:
            if not runtime_path.exists():
                logger.warning(f"Runtime path does not exist: {runtime_path}")
                continue

            # Create watcher for this path
            watcher = RuntimeWatcher(runtime_path, self._on_component_change)
            self.watchers.append(watcher)

            # Create observer
            observer = Observer()
            observer.schedule(watcher, str(runtime_path), recursive=True)
            observer.start()
            self.observers.append(observer)

            logger.info(f"Started watching runtime path: {runtime_path}")

        self.is_watching = True
        logger.info(f"Hot reload watching started for {len(self.observers)} paths")

    def stop_watching(self) -> None:
        """Stop watching runtime paths."""
        if not self.is_watching:
            return

        for observer in self.observers:
            observer.stop()
            observer.join()

        self.observers.clear()
        self.watchers.clear()
        self.is_watching = False

        logger.info("Hot reload watching stopped")

    def _on_component_change(self, change: ComponentChange) -> None:
        """Handle component change by notifying all callbacks."""
        logger.info(
            f"Component {change.change_type.value}: {change.component_type}/{change.component_id}"
        )

        for callback in self.reload_callbacks:
            try:
                callback(change)
            except Exception as e:
                callback_name = getattr(callback, "__name__", str(callback))
                logger.error(f"Error in reload callback {callback_name}: {e}")

    def __enter__(self) -> "HotReloader":
        """Context manager entry."""
        self.start_watching()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Context manager exit."""
        self.stop_watching()


class ComponentReloadManager:
    """
    Manages reloading of specific component types.

    Works with RuntimeLoader to reload components when they change.
    """

    def __init__(self, runtime_loader: Any) -> None:
        """
        Initialize component reload manager.

        Args:
            runtime_loader: RuntimeLoader instance to use for reloading
        """
        self.runtime_loader = runtime_loader
        self.reload_strategies = {
            "agent": self._reload_agent,
            "agent_type": self._reload_agent,  # Handle both singular and with _type
            "tool": self._reload_tool,
            "template": self._reload_template,
            "knowledge": self._reload_knowledge_pack,  # Match directory name
            "knowledge_pack": self._reload_knowledge_pack,
        }

        logger.info("Component reload manager initialized")

    def reload_component(self, change: ComponentChange) -> None:
        """
        Reload a specific component based on the change.

        Args:
            change: ComponentChange describing what changed
        """
        component_type = change.component_type

        if component_type not in self.reload_strategies:
            logger.warning(f"No reload strategy for component type: {component_type}")
            return

        strategy = self.reload_strategies[component_type]

        try:
            if change.change_type == ChangeType.DELETED:
                self._unload_component(change)
            else:
                strategy(change)

        except Exception as e:
            logger.error(
                f"Failed to reload {component_type} {change.component_id}: {e}"
            )

    def _reload_agent(self, change: ComponentChange) -> None:
        """Reload a specific agent."""
        agent_id = change.component_id

        logger.info(f"Reloading agent: {agent_id}")

        # Remove from loaded components if it exists
        component_key = f"agent_type:{agent_id}"
        if component_key in self.runtime_loader.loaded_components:
            del self.runtime_loader.loaded_components[component_key]
            logger.debug(f"Removed cached agent type: {agent_id}")

        # Reload just this agent
        try:
            # Load agent types (not agents)
            agent_types = self.runtime_loader.load_agent_types()
            if agent_id in agent_types:
                logger.info(f"Successfully reloaded agent type: {agent_id}")

                # Log agent type details
                agent_comp = agent_types[agent_id]
                agent_data = agent_comp.data
                logger.info(
                    f"Agent type {agent_id} details:",
                    description=agent_data.get("description"),
                    ai_config=agent_data.get("ai_config"),
                    template=agent_data.get("static_template"),
                )
            else:
                logger.warning(f"Agent {agent_id} not found after reload")

        except Exception as e:
            logger.error(f"Failed to reload agent {agent_id}: {e}")

    def _reload_tool(self, change: ComponentChange) -> None:
        """Reload a specific tool."""
        tool_id = change.component_id
        logger.info(f"Reloading tool: {tool_id}")

        # Remove from loaded components
        component_key = f"tool:{tool_id}"
        if component_key in self.runtime_loader.loaded_components:
            del self.runtime_loader.loaded_components[component_key]

        # Reload tools
        self.runtime_loader.load_tools()
        logger.info(f"Tool {tool_id} reloaded")

    def _reload_template(self, change: ComponentChange) -> None:
        """Reload a specific template."""
        template_id = change.component_id
        logger.info(f"Reloading template: {template_id}")

        # Remove from loaded components
        component_key = f"template:{template_id}"
        if component_key in self.runtime_loader.loaded_components:
            del self.runtime_loader.loaded_components[component_key]

        # Reload templates
        self.runtime_loader.load_templates()
        logger.info(f"Template {template_id} reloaded")

    def _reload_knowledge_pack(self, change: ComponentChange) -> None:
        """Reload a specific knowledge pack."""
        knowledge_id = change.component_id
        logger.info(f"Reloading knowledge pack: {knowledge_id}")

        # Remove from loaded components
        component_key = f"knowledge:{knowledge_id}"
        if component_key in self.runtime_loader.loaded_components:
            del self.runtime_loader.loaded_components[component_key]

        # Reload knowledge
        self.runtime_loader.load_knowledge()
        logger.info(f"Knowledge pack {knowledge_id} reloaded")

    def _unload_component(self, change: ComponentChange) -> None:
        """Unload a deleted component."""
        component_key = f"{change.component_type}:{change.component_id}"

        if component_key in self.runtime_loader.loaded_components:
            del self.runtime_loader.loaded_components[component_key]
            logger.info(f"Unloaded deleted component: {component_key}")
        else:
            logger.debug(f"Component not loaded, skipping unload: {component_key}")


def create_hot_reload_system(runtime_loader: Any) -> HotReloader:
    """
    Create a complete hot reload system for a RuntimeLoader.

    Args:
        runtime_loader: RuntimeLoader instance to enable hot reload for

    Returns:
        HotReloader instance configured for the loader
    """
    # Create hot reloader
    hot_reloader = HotReloader(runtime_loader.runtime_paths)

    # Create reload manager
    reload_manager = ComponentReloadManager(runtime_loader)

    # Connect them
    hot_reloader.add_reload_callback(reload_manager.reload_component)

    logger.info("Hot reload system created and configured")

    return hot_reloader
