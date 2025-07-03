"""
Base schema class for Mind-Swarm data models.

Provides common functionality for all schema classes.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, TypeVar

T = TypeVar("T", bound="BaseSchema")


class BaseSchema(ABC):
    """Abstract base class for all Mind-Swarm schemas."""

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        """
        Convert the schema to a dictionary representation.

        Returns:
            Dictionary representation of the schema
        """
        pass

    @classmethod
    @abstractmethod
    def from_dict(cls: type[T], data: dict[str, Any]) -> T:
        """
        Create an instance from a dictionary representation.

        Args:
            data: Dictionary containing the schema data

        Returns:
            New instance of the schema
        """
        pass

    def to_json_dict(self) -> dict[str, Any]:
        """
        Convert to a JSON-serializable dictionary.

        This method handles datetime serialization and other
        non-JSON types automatically.

        Returns:
            JSON-serializable dictionary
        """
        data = self.to_dict()
        result = self._convert_to_json_safe(data)
        assert isinstance(result, dict)
        return result

    def _convert_to_json_safe(self, obj: Any) -> Any:
        """
        Recursively convert an object to be JSON-safe.

        Args:
            obj: Object to convert

        Returns:
            JSON-safe version of the object
        """
        if isinstance(obj, datetime):
            return obj.isoformat()
        elif isinstance(obj, dict):
            return {k: self._convert_to_json_safe(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._convert_to_json_safe(item) for item in obj]
        elif isinstance(obj, tuple):
            return [self._convert_to_json_safe(item) for item in obj]
        elif hasattr(obj, "to_dict"):
            return self._convert_to_json_safe(obj.to_dict())
        else:
            return obj
