"""
Runtime component registry infrastructure.

Central registry for managing all loaded runtime components with
dependency tracking and lifecycle management.
"""

import threading
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from mindswarm.core.exceptions import ComponentError
from mindswarm.core.exceptions import RuntimeError as MindSwarmRuntimeError
from mindswarm.core.exceptions import ValidationError
from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ComponentRegistration:
    """Registration information for a runtime component."""
    id: str
    type: str  # agent, tool, template, knowledge
    name: str
    version: Optional[str]
    data: Dict[str, Any]
    dependencies: List[str] = field(default_factory=list)
    dependents: Set[str] = field(default_factory=set)
    loaded_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = field(default_factory=dict)
    module: Optional[Any] = None  # For Python modules


class RuntimeRegistry:
    """
    Central registry for all runtime components.

    Manages component lifecycle, dependencies, and provides
    lookup services for loaded runtime components.
    """

    def __init__(self) -> None:
        """Initialize empty runtime registry."""
        # Component storage by full ID (type:name)
        self._components: Dict[str, ComponentRegistration] = {}

        # Indexes for fast lookups
        self._by_type: Dict[str, Set[str]] = defaultdict(set)
        self._by_name: Dict[str, Set[str]] = defaultdict(set)

        # Thread safety
        self._lock = threading.RLock()

        # Statistics
        self._stats = {
            "registered": 0,
            "unregistered": 0,
            "lookups": 0,
            "errors": 0
        }

        logger.info("Runtime registry initialized")

    def register_component(
        self,
        component_type: str,
        component_id: str,
        component_data: Dict[str, Any],
        module: Optional[Any] = None,
        dependencies: Optional[List[str]] = None,
        version: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Register a component with the registry.

        Args:
            component_type: Type of component (agent, tool, etc.)
            component_id: Unique ID within type
            component_data: Component data/configuration
            module: Optional Python module for the component
            dependencies: List of component IDs this depends on
            version: Component version
            metadata: Additional metadata

        Returns:
            Full component key (type:id)

        Raises:
            ComponentError: If registration fails
        """
        with self._lock:
            # Create full component key
            full_id = f"{component_type}:{component_id}"

            # Check if already registered
            if full_id in self._components:
                raise ComponentError(
                    component_id=full_id,
                    operation="register",
                    message=f"Component already registered: {full_id}",
                    error_code="ALREADY_REGISTERED"
                )

            # Validate dependencies exist
            if dependencies:
                for dep_id in dependencies:
                    if dep_id not in self._components:
                        raise ComponentError(
                            component_id=full_id,
                            operation="register",
                            message=f"Dependency not found: {dep_id}",
                            error_code="MISSING_DEPENDENCY",
                            details={"component": full_id, "missing": dep_id}
                        )

            # Create registration
            registration = ComponentRegistration(
                id=full_id,
                type=component_type,
                name=component_id,
                version=version,
                data=component_data,
                dependencies=dependencies or [],
                metadata=metadata or {},
                module=module
            )

            # Store component
            self._components[full_id] = registration

            # Update indexes
            self._by_type[component_type].add(full_id)
            self._by_name[component_id].add(full_id)

            # Update dependency graph
            if dependencies:
                for dep_id in dependencies:
                    self._components[dep_id].dependents.add(full_id)

            # Update stats
            self._stats["registered"] += 1

            logger.info(
                "Component registered",
                component_id=full_id,
                type=component_type,
                dependencies=len(dependencies) if dependencies else 0
            )

            return full_id

    def unregister_component(self, component_id: str) -> bool:
        """
        Unregister a component from the registry.

        Args:
            component_id: Full component ID (type:name)

        Returns:
            True if unregistered, False if not found

        Raises:
            ComponentError: If component has dependents
        """
        with self._lock:
            if component_id not in self._components:
                logger.warning(
                    "Attempted to unregister non-existent component",
                    component_id=component_id
                )
                return False

            registration = self._components[component_id]

            # Check for dependents
            if registration.dependents:
                raise ComponentError(
                    component_id=component_id,
                    operation="unregister",
                    message=f"Cannot unregister component with dependents",
                    error_code="HAS_DEPENDENTS",
                    details={
                        "component": component_id,
                        "dependents": list(registration.dependents)
                    }
                )

            # Remove from dependencies
            for dep_id in registration.dependencies:
                if dep_id in self._components:
                    self._components[dep_id].dependents.discard(component_id)

            # Remove from indexes
            self._by_type[registration.type].discard(component_id)
            self._by_name[registration.name].discard(component_id)

            # Remove component
            del self._components[component_id]

            # Update stats
            self._stats["unregistered"] += 1

            logger.info(
                "Component unregistered",
                component_id=component_id,
                type=registration.type
            )

            return True

    def get_component(self, component_id: str) -> Optional[ComponentRegistration]:
        """
        Get a component by ID.

        Args:
            component_id: Full component ID (type:name)

        Returns:
            Component registration or None if not found
        """
        with self._lock:
            self._stats["lookups"] += 1
            return self._components.get(component_id)

    def get_component_data(self, component_id: str) -> Optional[Dict[str, Any]]:
        """Get component data by ID."""
        registration = self.get_component(component_id)
        return registration.data if registration else None

    def get_component_module(self, component_id: str) -> Optional[Any]:
        """Get component Python module by ID."""
        registration = self.get_component(component_id)
        return registration.module if registration else None

    def list_components(
        self,
        component_type: Optional[str] = None,
        name_pattern: Optional[str] = None
    ) -> List[ComponentRegistration]:
        """
        List all components, optionally filtered.

        Args:
            component_type: Filter by component type
            name_pattern: Filter by name pattern (substring match)

        Returns:
            List of component registrations
        """
        with self._lock:
            if component_type:
                # Filter by type
                component_ids = self._by_type.get(component_type, set())
            else:
                # All components
                component_ids = set(self._components.keys())

            # Apply name filter if provided
            if name_pattern:
                component_ids = {
                    cid for cid in component_ids
                    if name_pattern.lower() in self._components[cid].name.lower()
                }

            # Return sorted list
            return sorted(
                [self._components[cid] for cid in component_ids],
                key=lambda c: (c.type, c.name)
            )

    def get_component_dependencies(
        self,
        component_id: str,
        recursive: bool = False
    ) -> List[str]:
        """
        Get dependencies for a component.

        Args:
            component_id: Full component ID
            recursive: Include transitive dependencies

        Returns:
            List of dependency IDs
        """
        with self._lock:
            registration = self._components.get(component_id)
            if not registration:
                return []

            if not recursive:
                return registration.dependencies.copy()

            # Get recursive dependencies
            all_deps = set()
            to_process = set(registration.dependencies)

            while to_process:
                dep_id = to_process.pop()
                if dep_id not in all_deps:
                    all_deps.add(dep_id)

                    dep_reg = self._components.get(dep_id)
                    if dep_reg:
                        to_process.update(dep_reg.dependencies)

            return sorted(all_deps)

    def get_component_dependents(
        self,
        component_id: str,
        recursive: bool = False
    ) -> List[str]:
        """
        Get components that depend on this component.

        Args:
            component_id: Full component ID
            recursive: Include transitive dependents

        Returns:
            List of dependent component IDs
        """
        with self._lock:
            registration = self._components.get(component_id)
            if not registration:
                return []

            if not recursive:
                return sorted(registration.dependents)

            # Get recursive dependents
            all_deps = set()
            to_process = set(registration.dependents)

            while to_process:
                dep_id = to_process.pop()
                if dep_id not in all_deps:
                    all_deps.add(dep_id)

                    dep_reg = self._components.get(dep_id)
                    if dep_reg:
                        to_process.update(dep_reg.dependents)

            return sorted(all_deps)

    def validate_dependencies(self) -> Dict[str, List[str]]:
        """
        Validate all dependency relationships.

        Returns:
            Dict of component IDs with missing dependencies
        """
        with self._lock:
            missing = {}

            for comp_id, registration in self._components.items():
                missing_deps = [
                    dep for dep in registration.dependencies
                    if dep not in self._components
                ]

                if missing_deps:
                    missing[comp_id] = missing_deps

            return missing

    def get_load_order(self, component_ids: List[str]) -> List[str]:
        """
        Get topologically sorted load order for components.

        Args:
            component_ids: Components to load

        Returns:
            Ordered list respecting dependencies

        Raises:
            ComponentError: If circular dependencies detected
        """
        with self._lock:
            # Build dependency graph
            graph = {}
            in_degree = {}

            # Initialize with requested components
            for comp_id in component_ids:
                if comp_id not in self._components:
                    raise ComponentError(
                        component_id=comp_id,
                        operation="get_load_order",
                        message=f"Component not found: {comp_id}",
                        error_code="NOT_FOUND"
                    )

                graph[comp_id] = []
                in_degree[comp_id] = 0

            # Add dependencies
            for comp_id in component_ids:
                registration = self._components[comp_id]
                for dep_id in registration.dependencies:
                    if dep_id not in graph:
                        graph[dep_id] = []
                        in_degree[dep_id] = 0

                    graph[dep_id].append(comp_id)
                    in_degree[comp_id] += 1

            # Topological sort
            queue = [cid for cid, degree in in_degree.items() if degree == 0]
            result = []

            while queue:
                comp_id = queue.pop(0)
                result.append(comp_id)

                for dependent in graph.get(comp_id, []):
                    in_degree[dependent] -= 1
                    if in_degree[dependent] == 0:
                        queue.append(dependent)

            # Check for circular dependencies
            if len(result) != len(in_degree):
                raise ComponentError(
                    component_id="multiple",
                    operation="get_load_order",
                    message="Circular dependency detected",
                    error_code="CIRCULAR_DEPENDENCY"
                )

            return result

    def get_statistics(self) -> Dict[str, Any]:
        """Get registry statistics."""
        with self._lock:
            return {
                **self._stats,
                "total_components": len(self._components),
                "by_type": {
                    comp_type: len(ids)
                    for comp_type, ids in self._by_type.items()
                }
            }

    def clear(self) -> None:
        """Clear all registered components."""
        with self._lock:
            self._components.clear()
            self._by_type.clear()
            self._by_name.clear()
            logger.info("Registry cleared")
