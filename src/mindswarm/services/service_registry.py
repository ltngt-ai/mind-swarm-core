"""
Central service registry for MindSwarm.

Provides a singleton registry for all core services, ensuring tools and other
components can access properly initialized service instances.
"""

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
