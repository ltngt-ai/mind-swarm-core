"""
Central service registry for Mind-Swarm.

Provides a singleton registry for all core services, ensuring tools and other
components can access properly initialized service instances.
"""

from typing import Any, TypeVar

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


class ServiceRegistry:
    """Registry for managing service instances."""

    _instance: "ServiceRegistry | None" = None

    def __new__(cls) -> "ServiceRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return

        self._services: dict[type, Any] = {}
        self._initialized: bool = True
        logger.debug("Initialized service registry")

    def register(self, service_type: type[T], instance: T) -> None:
        """
        Register a service instance.

        Args:
            service_type: The type/class of the service
            instance: The service instance
        """
        self._services[service_type] = instance
        logger.debug(f"Registered service: {service_type.__name__}")

    def get(self, service_type: type[T]) -> T | None:
        """
        Get a service instance by type.

        Args:
            service_type: The type/class of the service

        Returns:
            The service instance or None if not found
        """
        return self._services.get(service_type)

    def get_required(self, service_type: type[T]) -> T:
        """
        Get a service instance, raise if not found.

        Args:
            service_type: The type/class of the service

        Returns:
            The service instance

        Raises:
            ValueError: If service is not registered
        """
        service = self.get(service_type)
        if service is None:
            raise ValueError(
                f"Service {service_type.__name__} not registered. "
                f"Available services: {[t.__name__ for t in self._services.keys()]}"
            )
        return service

    def clear(self) -> None:
        """Clear all services (mainly for testing)."""
        self._services.clear()
        self._initialized = False
        logger.debug("Cleared all services from registry")

    def is_registered(self, service_type: type[T]) -> bool:
        """Check if a service type is registered."""
        return service_type in self._services

    @property
    def registered_services(self) -> dict[str, Any]:
        """Get a dictionary of all registered services (for debugging)."""
        return {
            service_type.__name__: instance
            for service_type, instance in self._services.items()
        }


# Global accessor
_registry = ServiceRegistry()


def get_service_registry() -> ServiceRegistry:
    """Get the global service registry instance."""
    return _registry
