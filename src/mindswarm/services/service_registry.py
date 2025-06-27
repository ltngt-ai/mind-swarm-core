"""
Central service registry for MindSwarm.

Provides a singleton registry for all core services, ensuring tools and other
components can access properly initialized service instances.
"""
from typing import Dict, Any, Optional, Type, TypeVar, Protocol
import threading
import logging

logger = logging.getLogger(__name__)

T = TypeVar('T')


class ServiceProtocol(Protocol):
    """Base protocol that all services should follow."""
    pass


class ServiceRegistry:
    """
    Central registry for all MindSwarm services.
    
    This singleton ensures that all components have access to the same
    properly initialized service instances.
    """
    
    _instance: Optional['ServiceRegistry'] = None
    _lock = threading.Lock()
    
    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._services: Dict[Type, Any] = {}
                cls._instance._initialized = False
            return cls._instance
    
    def register(self, service_type: Type[T], instance: T) -> None:
        """
        Register a service instance.
        
        Args:
            service_type: The type/class of the service
            instance: The service instance
        """
        if service_type in self._services:
            logger.warning(f"Service {service_type.__name__} already registered, overwriting")
        
        self._services[service_type] = instance
        logger.debug(f"Registered service: {service_type.__name__}")
    
    def unregister(self, service_type: Type[T]) -> None:
        """
        Unregister a service.
        
        Args:
            service_type: The type/class of the service to remove
        """
        if service_type in self._services:
            del self._services[service_type]
            logger.debug(f"Unregistered service: {service_type.__name__}")
    
    def get(self, service_type: Type[T]) -> Optional[T]:
        """
        Get a service instance by type.
        
        Args:
            service_type: The type/class of the service
            
        Returns:
            The service instance or None if not found
        """
        return self._services.get(service_type)
    
    def get_required(self, service_type: Type[T]) -> T:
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
    
    def is_registered(self, service_type: Type[T]) -> bool:
        """Check if a service type is registered."""
        return service_type in self._services
    
    @property
    def registered_services(self) -> Dict[str, Any]:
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