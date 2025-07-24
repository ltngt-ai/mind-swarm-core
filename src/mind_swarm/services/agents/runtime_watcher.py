"""
Runtime Component File Watcher

Watches for changes to runtime components (tools, agents, templates, prompts),
automatically reloading them without requiring a server restart. This enables
rapid development and testing of all runtime components.

Supports:
- Multiple runtime paths (overlay support)
- Component dependencies (e.g., agents depend on templates)
- Flexible registration system for change notifications

Note: Watchdog debug logs are suppressed in core/logging.py. To enable them for
debugging file watching issues, temporarily comment out the watchdog log
suppression lines in setup_basic_logging().
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from watchdog.events import DirModifiedEvent, FileModifiedEvent, FileSystemEventHandler
from watchdog.observers import Observer

from mind_swarm.core.logging import get_logger
from mind_swarm.utils.constants import MIND_SWARM_ROOT

logger = get_logger(__name__)

# Exports
__all__ = [
    "ComponentType",
    "ComponentChange",
    "RuntimeWatcher",
    "get_runtime_watcher",
    "stop_runtime_watcher",
]


class ComponentType(Enum):
    """Types of runtime components."""

    AGENT = "agent_types"
    TOOL = "tools"
    TEMPLATE = "templates"
    KNOWLEDGE = "knowledge_packs"


@dataclass
class ComponentChange:
    """Represents a change to a runtime component."""

    component_type: ComponentType
    component_id: str
    file_path: Path
    runtime_path: Path  # Which runtime repo this came from
    timestamp: float


class RuntimeFileHandler(FileSystemEventHandler):
    """Handles file system events for runtime component files."""

    def __init__(self, runtime_path: Path, callback: Callable[[Path, Path], None]):
        """
        Initialize the handler.

        Args:
            runtime_path: The runtime repository path being watched
            callback: Function to call when files change (file_path, runtime_path)
        """
        self.runtime_path = runtime_path
        self.callback = callback
        self._last_modified: dict[str, float] = {}

    def on_modified(self, event: DirModifiedEvent | FileModifiedEvent) -> None:
        """Handle file modification events."""
        if event.is_directory:
            return

        # Watch .yaml, .yml, .py, and .j2 files
        src_path = str(event.src_path)  # Convert to str to handle both bytes and str
        path = Path(src_path)
        if path.suffix not in [".yaml", ".yml", ".py", ".j2"]:
            return

        # Skip schema files and __pycache__
        if path.name in ["schema.yaml", "schema.yml"] or "__pycache__" in path.parts:
            return

        # Debounce - some editors trigger multiple events
        now = datetime.now().timestamp()
        last_modified = self._last_modified.get(src_path, 0)
        if now - last_modified < 0.5:  # Within 500ms
            return

        self._last_modified[src_path] = now

        logger.info(f"Detected change in: {src_path}")
        self.callback(path, self.runtime_path)


class RuntimeWatcher:
    """
    Watches runtime components (tools, agents, templates, knowledge) for changes.

    This enables hot-reloading of all runtime components during development
    without restarting the server. Supports multiple runtime paths and
    cascading updates for dependent components.
    """

    def __init__(self, runtime_paths: list[Path]):
        """
        Initialize the runtime watcher.

        Args:
            runtime_paths: List of runtime repository paths to watch
        """
        self.runtime_paths = [Path(p).resolve() for p in runtime_paths]

        # Observers for each runtime path
        self._observers: list[Any] = []  # Using Any to avoid type alias issue
        self._running = False

        # Component change listeners
        # Key: ComponentType, Value: List of callbacks
        self._component_listeners: dict[
            ComponentType, list[Callable[[ComponentChange], None]]
        ] = {comp_type: [] for comp_type in ComponentType}

        # Dependency mapping - what needs to be notified when something changes
        self._dependencies = {
            ComponentType.TEMPLATE: [ComponentType.AGENT],  # Agents depend on templates
            # Add more dependencies as needed
        }

        logger.info(
            f"RuntimeWatcher initialized with {len(self.runtime_paths)} runtime paths"
        )

    def start(self) -> None:
        """Start watching for file changes."""
        if self._running:
            logger.warning("RuntimeWatcher already running")
            return

        # Create observer for each runtime path
        for runtime_path in self.runtime_paths:
            if not runtime_path.exists():
                logger.warning(f"Runtime path does not exist: {runtime_path}")
                continue

            observer = Observer()

            # Watch each component type directory
            for comp_type in ComponentType:
                comp_dir = runtime_path / comp_type.value
                if comp_dir.exists():
                    handler = RuntimeFileHandler(runtime_path, self._handle_file_change)
                    observer.schedule(handler, str(comp_dir), recursive=True)
                    logger.info(f"Watching {comp_type.value} in {runtime_path}")

            observer.start()
            self._observers.append(observer)

        self._running = True
        logger.info(f"RuntimeWatcher started with {len(self._observers)} observers")

    def stop(self) -> None:
        """Stop watching for file changes."""
        if not self._running:
            return

        for observer in self._observers:
            if observer is not None:
                observer.stop()
                observer.join()

        self._observers.clear()
        self._running = False
        logger.info("RuntimeWatcher stopped")

    def register_listener(
        self, component_type: ComponentType, callback: Callable[[ComponentChange], None]
    ) -> None:
        """
        Register a callback to be notified when a component type changes.

        Args:
            component_type: Type of component to watch
            callback: Function to call with ComponentChange
        """
        self._component_listeners[component_type].append(callback)
        logger.debug(f"Registered listener for {component_type.value}")

    def unregister_listener(
        self, component_type: ComponentType, callback: Callable[[ComponentChange], None]
    ) -> None:
        """
        Unregister a component change callback.

        Args:
            component_type: Type of component
            callback: Callback to remove
        """
        if callback in self._component_listeners[component_type]:
            self._component_listeners[component_type].remove(callback)
            logger.debug(f"Unregistered listener for {component_type.value}")

    def _handle_file_change(self, file_path: Path, runtime_path: Path) -> None:
        """
        Handle a file change event.

        Args:
            file_path: Path to the changed file
            runtime_path: The runtime repository this file belongs to
        """
        try:
            # Determine component type from path
            rel_path = file_path.relative_to(runtime_path)
            if not rel_path.parts:
                return

            # First directory determines component type
            comp_dir = rel_path.parts[0]
            component_type = None
            for ct in ComponentType:
                if ct.value == comp_dir:
                    component_type = ct
                    break

            if not component_type:
                logger.debug(f"Unknown component directory: {comp_dir}")
                return

            # Extract component ID (filename without extension)
            component_id = file_path.stem

            # Create change notification
            change = ComponentChange(
                component_type=component_type,
                component_id=component_id,
                file_path=file_path,
                runtime_path=runtime_path,
                timestamp=datetime.now().timestamp(),
            )

            # Notify direct listeners
            self._notify_listeners(component_type, change)

            # Handle cascading dependencies
            if component_type in self._dependencies:
                for dependent_type in self._dependencies[component_type]:
                    logger.info(
                        f"Cascading change from {component_type.value} to {dependent_type.value}"
                    )
                    # Create a synthetic change for dependent components
                    dependent_change = ComponentChange(
                        component_type=dependent_type,
                        component_id=f"cascade_from_{component_id}",
                        file_path=file_path,
                        runtime_path=runtime_path,
                        timestamp=datetime.now().timestamp(),
                    )
                    self._notify_listeners(dependent_type, dependent_change)

        except Exception as e:
            logger.error(f"Error handling file change {file_path}: {e}")

    def _notify_listeners(
        self, component_type: ComponentType, change: ComponentChange
    ) -> None:
        """
        Notify all registered listeners for a component type.

        Args:
            component_type: Type of component that changed
            change: The change details
        """
        listeners = self._component_listeners.get(component_type, [])
        if listeners:
            logger.info(
                f"Notifying {len(listeners)} listeners about {component_type.value}/{change.component_id} change"
            )
            for callback in listeners[
                :
            ]:  # Copy list to avoid modification during iteration
                try:
                    callback(change)
                except Exception as e:
                    logger.error(f"Error in component listener callback: {e}")

    def __enter__(self) -> "RuntimeWatcher":
        """Context manager entry."""
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object | None,
    ) -> None:
        """Context manager exit."""
        self.stop()


# Global instance
_runtime_watcher: RuntimeWatcher | None = None


def get_runtime_watcher(runtime_paths: list[Path] | None = None) -> RuntimeWatcher:
    """
    Get the global runtime watcher instance.

    Args:
        runtime_paths: List of runtime paths. Only used on first call.

    Returns:
        RuntimeWatcher instance
    """
    global _runtime_watcher
    if _runtime_watcher is None:
        if runtime_paths is None:
            # Use PathManager to get runtime paths
            try:
                from mind_swarm.services.path_manager import get_path_manager

                path_manager = get_path_manager()
                runtime_paths = path_manager.get_runtime_paths()
            except Exception:
                # Fallback to sibling directory if PathManager not available
                default_runtime = MIND_SWARM_ROOT.parent / "mind-swarm-runtime"
                runtime_paths = [default_runtime] if default_runtime.exists() else []

        _runtime_watcher = RuntimeWatcher(runtime_paths)
        _runtime_watcher.start()
    return _runtime_watcher


def stop_runtime_watcher() -> None:
    """Stop the global runtime watcher."""
    global _runtime_watcher
    if _runtime_watcher:
        _runtime_watcher.stop()
        _runtime_watcher = None
