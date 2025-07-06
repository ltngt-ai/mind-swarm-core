from abc import ABC, abstractmethod
from typing import Any


class ContextProvider(ABC):
    """
    Abstract interface for unified context management.
    Provides message storage/retrieval and context metadata operations.
    """

    @abstractmethod
    def store_message(self, message: dict[str, Any]) -> None:
        """
        Store a message in the context.
        """
        pass

    @abstractmethod
    async def retrieve_messages(self) -> list[dict[str, Any]]:
        """
        Retrieve all messages from the context.
        Returns:
            list: List of stored messages.
        """
        pass

    @abstractmethod
    def set_metadata(self, key: str, value: Any) -> None:
        """
        Set a metadata value for the context.
        """
        pass

    @abstractmethod
    def get_metadata(self, key: str, default: Any = None) -> Any:
        """
        Retrieve a metadata value by key.
        Returns:
            The value for the given key, or default if not set.
        """
        pass
