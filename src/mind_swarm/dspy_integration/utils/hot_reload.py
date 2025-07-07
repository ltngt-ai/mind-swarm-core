"""Hot-reload support for DSPy optimized modules."""

import asyncio
import logging
import pickle
from datetime import datetime
from pathlib import Path
from typing import Any

from watchdog.events import FileModifiedEvent, FileSystemEventHandler
from watchdog.observers import Observer

from ..core.base import DSPyModule
from ..core.config import DSPyConfig

logger = logging.getLogger(__name__)


class DSPyModuleCache:
    """Cache for DSPy optimized modules with hot-reload support."""

    def __init__(self, cache_dir: Path | None = None):
        """Initialize the module cache.

        Args:
            cache_dir: Directory to watch for optimized modules
        """
        self.cache_dir = cache_dir or Path("/tmp/mindswarm/dspy_optimized")
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        self._modules: dict[str, DSPyModule] = {}
        self._load_times: dict[str, datetime] = {}
        self._file_paths: dict[str, Path] = {}

        # Load existing modules
        self._load_all_modules()

    def _load_all_modules(self) -> None:
        """Load all optimized modules from cache directory."""
        for file_path in self.cache_dir.glob("*.pkl"):
            try:
                module_name = file_path.stem
                self._load_module(module_name, file_path)
            except Exception as e:
                logger.error(f"Failed to load module {file_path}: {e}")

    def _load_module(self, name: str, file_path: Path) -> DSPyModule | None:
        """Load a single module from file.

        Args:
            name: Module name
            file_path: Path to the pickled module

        Returns:
            Loaded module or None if failed
        """
        try:
            with open(file_path, "rb") as f:
                module = pickle.load(f)

            self._modules[name] = module
            self._load_times[name] = datetime.now()
            self._file_paths[name] = file_path

            logger.info(f"Loaded DSPy module: {name} from {file_path}")
            return module  # type: ignore[no-any-return]

        except Exception as e:
            logger.error(f"Failed to load module {name} from {file_path}: {e}")
            return None

    def get_module(self, name: str) -> DSPyModule | None:
        """Get a module by name.

        Args:
            name: Module name

        Returns:
            Module instance or None if not found
        """
        return self._modules.get(name)

    def reload_module(self, name: str) -> bool:
        """Reload a specific module.

        Args:
            name: Module name to reload

        Returns:
            True if successful
        """
        if name not in self._file_paths:
            logger.warning(f"Module {name} not found in cache")
            return False

        file_path = self._file_paths[name]
        if not file_path.exists():
            logger.warning(f"Module file {file_path} no longer exists")
            self._remove_module(name)
            return False

        module = self._load_module(name, file_path)
        return module is not None

    def _remove_module(self, name: str) -> None:
        """Remove a module from cache.

        Args:
            name: Module name to remove
        """
        self._modules.pop(name, None)
        self._load_times.pop(name, None)
        self._file_paths.pop(name, None)
        logger.info(f"Removed module {name} from cache")

    def list_modules(self) -> dict[str, dict[str, Any]]:
        """List all cached modules.

        Returns:
            Dictionary of module info
        """
        return {
            name: {
                "loaded_at": self._load_times[name].isoformat(),
                "file_path": str(self._file_paths[name]),
                "exists": self._file_paths[name].exists(),
            }
            for name in self._modules
        }


class DSPyHotReloadHandler(FileSystemEventHandler):
    """File system event handler for hot-reloading DSPy modules."""

    def __init__(self, cache: DSPyModuleCache):
        """Initialize the handler.

        Args:
            cache: Module cache to update
        """
        self.cache = cache
        self._reload_queue: set[str] = set()
        self._reload_task: asyncio.Task | None = None

    def on_modified(self, event: FileModifiedEvent) -> None:
        """Handle file modification events.

        Args:
            event: File system event
        """
        if event.is_directory or not event.src_path.endswith(".pkl"):
            return

        file_path = Path(event.src_path)
        module_name = file_path.stem

        logger.info(f"Detected change in module: {module_name}")
        self._reload_queue.add(module_name)

        # Schedule reload
        if self._reload_task is None or self._reload_task.done():
            self._reload_task = asyncio.create_task(self._process_reloads())

    async def _process_reloads(self) -> None:
        """Process queued module reloads."""
        # Wait a bit for multiple changes to settle
        await asyncio.sleep(0.5)

        modules_to_reload = list(self._reload_queue)
        self._reload_queue.clear()

        for module_name in modules_to_reload:
            if self.cache.reload_module(module_name):
                logger.info(f"Successfully reloaded module: {module_name}")
            else:
                logger.error(f"Failed to reload module: {module_name}")


class DSPyHotReloadManager:
    """Manager for DSPy module hot-reloading."""

    def __init__(self, config: DSPyConfig | None = None):
        """Initialize the hot-reload manager.

        Args:
            config: DSPy configuration
        """
        self.config = config or DSPyConfig()
        self.cache_dir = Path(self.config.optimization_cache_dir) / "modules"
        self.cache = DSPyModuleCache(self.cache_dir)

        self._observer: Observer | None = None
        self._handler: DSPyHotReloadHandler | None = None

    def start(self) -> None:
        """Start watching for module changes."""
        if not self.config.enable_hot_reload:
            logger.info("Hot-reload is disabled in configuration")
            return

        if self._observer is not None:
            logger.warning("Hot-reload already started")
            return

        self._handler = DSPyHotReloadHandler(self.cache)
        self._observer = Observer()
        self._observer.schedule(self._handler, str(self.cache_dir), recursive=False)

        self._observer.start()
        logger.info(f"Started hot-reload monitoring for: {self.cache_dir}")

    def stop(self) -> None:
        """Stop watching for module changes."""
        if self._observer is not None:
            self._observer.stop()
            self._observer.join()
            self._observer = None
            logger.info("Stopped hot-reload monitoring")

    def get_module(self, agent_type: str) -> DSPyModule | None:
        """Get an optimized module for an agent type.

        Args:
            agent_type: Type of agent

        Returns:
            Optimized module or None
        """
        # Try specific agent type first
        module = self.cache.get_module(agent_type)
        if module:
            return module

        # Try with _optimized suffix
        module = self.cache.get_module(f"{agent_type}_optimized")
        if module:
            return module

        return None

    def save_module(self, module: DSPyModule, agent_type: str) -> Path:
        """Save an optimized module for hot-reload.

        Args:
            module: DSPy module to save
            agent_type: Agent type identifier

        Returns:
            Path where module was saved
        """
        file_path = self.cache_dir / f"{agent_type}_optimized.pkl"
        module.save(str(file_path))

        # Reload to update cache
        self.cache.reload_module(f"{agent_type}_optimized")

        return file_path

    def list_optimized_modules(self) -> dict[str, dict[str, Any]]:
        """List all available optimized modules.

        Returns:
            Dictionary of module information
        """
        return self.cache.list_modules()

    def __enter__(self) -> "DSPyHotReloadManager":
        """Context manager entry."""
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Context manager exit."""
        self.stop()


# Global instance for easy access
_hot_reload_manager: DSPyHotReloadManager | None = None


def get_hot_reload_manager() -> DSPyHotReloadManager:
    """Get the global hot-reload manager instance.

    Returns:
        Hot-reload manager
    """
    global _hot_reload_manager
    if _hot_reload_manager is None:
        _hot_reload_manager = DSPyHotReloadManager()
        _hot_reload_manager.start()
    return _hot_reload_manager


def get_optimized_module(agent_type: str) -> DSPyModule | None:
    """Get an optimized module for an agent type.

    Args:
        agent_type: Type of agent

    Returns:
        Optimized module or None
    """
    manager = get_hot_reload_manager()
    return manager.get_module(agent_type)
