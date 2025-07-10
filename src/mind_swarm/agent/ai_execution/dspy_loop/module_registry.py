"""DSPy module registry for managing agent-specific modules.

This registry allows loading and managing DSPy modules from runtime directories,
enabling agent-specific behavior extensions.
"""

import importlib.util
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import dspy

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)

if TYPE_CHECKING:
    pass


class DSPyModuleInfo:
    """Information about a loaded DSPy module."""

    def __init__(
        self,
        module_id: str,
        module_class: type[dspy.Module],
        agent_types: list[str],
        priority: int = 0,
        source_path: Path | None = None,
        metadata: dict[str, Any] | None = None,
    ):
        self.module_id = module_id
        self.module_class = module_class
        self.agent_types = agent_types
        self.priority = priority
        self.source_path = source_path
        self.metadata = metadata or {}
        self._instance: dspy.Module | None = None

    def get_instance(self) -> dspy.Module:
        """Get or create module instance."""
        if self._instance is None:
            self._instance = self.module_class()
        return self._instance

    def clear_instance(self) -> None:
        """Clear cached instance (useful for hot reload)."""
        self._instance = None


class DSPyModuleRegistry:
    """Registry for managing DSPy modules."""

    def __init__(self) -> None:
        self._modules: dict[str, DSPyModuleInfo] = {}
        self._agent_modules: dict[str, list[str]] = {}  # agent_type -> [module_ids]
        self._runtime_paths: list[Path] = []
        self._file_watchers: dict[Path, float] = {}  # For hot reload

    def add_runtime_path(self, path: Path) -> None:
        """Add a runtime path to search for modules."""
        if path not in self._runtime_paths:
            self._runtime_paths.append(path)
            logger.info(f"Added runtime path for DSPy modules: {path}")

    def load_modules_from_runtime(self) -> None:
        """Load all DSPy modules from runtime directories."""
        for runtime_path in self._runtime_paths:
            modules_dir = runtime_path / "dspy_modules"
            if modules_dir.exists() and modules_dir.is_dir():
                self._load_modules_from_directory(modules_dir)

    def _load_modules_from_directory(self, directory: Path) -> None:
        """Load modules from a specific directory."""
        logger.info(f"Loading DSPy modules from {directory}")

        # Add directory to Python path temporarily
        sys_path_added = False
        if str(directory.parent) not in sys.path:
            sys.path.insert(0, str(directory.parent))
            sys_path_added = True

        try:
            # Load modules from root directory
            for module_file in directory.glob("*.py"):
                if module_file.name.startswith("_"):
                    continue  # Skip private files

                try:
                    self._load_module_file(module_file)
                except Exception as e:
                    logger.error(f"Failed to load module {module_file}: {e}")

            # Load composable modules from subdirectory
            composable_dir = directory / "composable"
            if composable_dir.exists() and composable_dir.is_dir():
                logger.info(f"Loading composable modules from {composable_dir}")

                # Load modules from root of composable directory
                for module_file in composable_dir.glob("*.py"):
                    if module_file.name.startswith("_"):
                        continue

                    try:
                        self._load_composable_module_file(module_file)
                    except Exception as e:
                        logger.error(
                            f"Failed to load composable module {module_file}: {e}"
                        )

                # Recursively load modules from subdirectories
                for subdir in composable_dir.iterdir():
                    if subdir.is_dir() and not subdir.name.startswith("_"):
                        logger.info(
                            f"Loading composable modules from subdirectory {subdir}"
                        )
                        for module_file in subdir.rglob("*.py"):
                            if module_file.name.startswith("_") or "__pycache__" in str(
                                module_file
                            ):
                                continue

                            try:
                                self._load_composable_module_file(module_file)
                            except Exception as e:
                                logger.error(
                                    f"Failed to load composable module {module_file}: {e}"
                                )

        finally:
            # Clean up sys.path
            if sys_path_added:
                sys.path.remove(str(directory.parent))

    def _load_module_file(self, file_path: Path) -> None:
        """Load a single module file."""
        module_name = file_path.stem
        spec = importlib.util.spec_from_file_location(
            f"dspy_modules.{module_name}", file_path
        )
        if spec and spec.loader:
            module = importlib.util.module_from_spec(spec)
            sys.modules[f"dspy_modules.{module_name}"] = module
            spec.loader.exec_module(module)

            # Look for module info - support multiple modules per file
            module_infos = []

            # Check for MODULE_INFO (single module)
            if hasattr(module, "MODULE_INFO"):
                info = module.MODULE_INFO
                module_class = info.get("class")
                if module_class and issubclass(module_class, dspy.Module):
                    module_infos.append(info)

            # Check for multiple module infos (e.g., UI_TASK_COMPLETION_INFO)
            for attr_name in dir(module):
                if attr_name.endswith("_INFO") and attr_name != "MODULE_INFO":
                    info = getattr(module, attr_name)
                    if isinstance(info, dict) and "class" in info:
                        module_class = info.get("class")
                        if module_class and issubclass(module_class, dspy.Module):
                            module_infos.append(info)

            # Register all found modules
            for info in module_infos:
                module_class = info.get("class")
                module_id = info.get("id", module_name)
                agent_types = info.get("agent_types", [])
                priority = info.get("priority", 0)

                module_info = DSPyModuleInfo(
                    module_id=module_id,
                    module_class=module_class,
                    agent_types=agent_types,
                    priority=priority,
                    source_path=file_path,
                    metadata=info.get("metadata", {}),
                )

                self.register_module(module_info)
                logger.info(
                    f"Loaded DSPy module '{module_id}' for agents: {agent_types}"
                )

            # Track file for hot reload if any modules were loaded
            if module_infos:
                self._file_watchers[file_path] = file_path.stat().st_mtime

    def register_module(self, module_info: DSPyModuleInfo) -> None:
        """Register a DSPy module."""
        # Clear any existing instance if re-registering
        if module_info.module_id in self._modules:
            old_info = self._modules[module_info.module_id]
            old_info.clear_instance()

        self._modules[module_info.module_id] = module_info

        # Update agent type mappings
        for agent_type in module_info.agent_types:
            if agent_type not in self._agent_modules:
                self._agent_modules[agent_type] = []

            # Remove old reference if exists
            if module_info.module_id in self._agent_modules[agent_type]:
                self._agent_modules[agent_type].remove(module_info.module_id)

            # Add new reference
            self._agent_modules[agent_type].append(module_info.module_id)

            # Sort by priority
            self._agent_modules[agent_type].sort(
                key=lambda mid: self._modules[mid].priority, reverse=True
            )

    def get_modules_for_agent(self, agent_type: str) -> list[DSPyModuleInfo]:
        """Get all modules applicable to an agent type."""
        modules = []

        # Get agent-specific modules
        if agent_type in self._agent_modules:
            for module_id in self._agent_modules[agent_type]:
                if module_id in self._modules:
                    modules.append(self._modules[module_id])

        # Get universal modules (those with empty agent_types)
        for module_info in self._modules.values():
            if not module_info.agent_types and module_info not in modules:
                modules.append(module_info)

        return modules

    def get_module(self, module_id: str) -> DSPyModuleInfo | None:
        """Get a specific module by ID."""
        return self._modules.get(module_id)

    def list_module_ids(self) -> list[str]:
        """Get a list of all registered module IDs."""
        return list(self._modules.keys())

    def check_for_updates(self) -> list[str]:
        """Check for file updates and reload if necessary."""
        updated_modules = []

        for file_path, last_mtime in list(self._file_watchers.items()):
            if file_path.exists():
                current_mtime = file_path.stat().st_mtime
                if current_mtime > last_mtime:
                    logger.info(f"Detected change in {file_path}, reloading...")
                    try:
                        # Check if it's a composable module
                        if "composable" in str(file_path):
                            self._load_composable_module_file(file_path)
                        else:
                            self._load_module_file(file_path)
                        self._file_watchers[file_path] = current_mtime
                        updated_modules.append(file_path.stem)
                    except Exception as e:
                        logger.error(f"Failed to reload {file_path}: {e}")
            else:
                # File was deleted
                logger.info(f"Module file {file_path} was deleted")
                del self._file_watchers[file_path]
                # TODO: Remove module from registry

        return updated_modules

    def _load_composable_module_file(self, file_path: Path) -> None:
        """Load a composable module file."""
        module_name = file_path.stem

        # Build the module path based on the file's location relative to dspy_modules
        relative_parts: list[str] = []
        current = file_path.parent
        while current.name != "dspy_modules" and current != current.parent:
            relative_parts.insert(0, current.name)
            current = current.parent

        # Construct the full module name
        if relative_parts:
            full_module_name = f"dspy_modules.{'.'.join(relative_parts)}.{module_name}"
        else:
            full_module_name = f"dspy_modules.{module_name}"

        spec = importlib.util.spec_from_file_location(full_module_name, file_path)
        if spec and spec.loader:
            module = importlib.util.module_from_spec(spec)
            sys.modules[full_module_name] = module
            spec.loader.exec_module(module)

            # Look for classes that inherit from ComposableModule
            import inspect

            for name, obj in inspect.getmembers(module, inspect.isclass):
                # Skip imported classes
                if obj.__module__ != module.__name__:
                    continue

                # Check if it's a ComposableModule subclass
                try:
                    from .composable_module import ComposableModule

                    if issubclass(obj, ComposableModule) and obj != ComposableModule:
                        # Create module info from class attributes
                        module_id = getattr(obj, "module_id", name.lower())
                        agent_types = getattr(obj, "agent_types", [])
                        priority = getattr(obj, "priority", 0)

                        module_info = DSPyModuleInfo(
                            module_id=module_id,
                            module_class=obj,
                            agent_types=agent_types,
                            priority=priority,
                            source_path=file_path,
                            metadata={
                                "module_type": getattr(obj, "module_type", "unknown"),
                                "description": getattr(obj, "module_description", ""),
                                "composable": True,
                            },
                        )

                        self.register_module(module_info)
                        logger.info(
                            f"Loaded composable module '{module_id}' for agents: {agent_types}"
                        )
                except ImportError:
                    pass  # ComposableModule not available

            # Track file for hot reload
            self._file_watchers[file_path] = file_path.stat().st_mtime


# Global registry instance
_registry: DSPyModuleRegistry | None = None


def get_dspy_module_registry() -> DSPyModuleRegistry:
    """Get the global DSPy module registry."""
    global _registry
    if _registry is None:
        _registry = DSPyModuleRegistry()
    return _registry
