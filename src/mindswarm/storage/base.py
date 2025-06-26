"""
Base storage class for MindSwarm.

Provides abstract interface for storage implementations.
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional, TypeVar, Generic

from ..schemas.base import BaseSchema

T = TypeVar('T', bound=BaseSchema)


class StorageError(Exception):
    """Base exception for storage errors."""
    pass


class BaseStorage(ABC, Generic[T]):
    """Abstract base class for storage implementations."""
    
    def __init__(self, storage_path: Path):
        """
        Initialize storage.
        
        Args:
            storage_path: Path to storage location
        """
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
    
    @abstractmethod
    async def save(self, item_id: str, item: T) -> None:
        """
        Save an item to storage.
        
        Args:
            item_id: Unique identifier for the item
            item: Item to save
            
        Raises:
            StorageError: If save fails
        """
        pass
    
    @abstractmethod
    async def load(self, item_id: str, item_class: type[T]) -> Optional[T]:
        """
        Load an item from storage.
        
        Args:
            item_id: Unique identifier for the item
            item_class: Class to instantiate the item
            
        Returns:
            The loaded item or None if not found
            
        Raises:
            StorageError: If load fails
        """
        pass
    
    @abstractmethod
    async def delete(self, item_id: str) -> bool:
        """
        Delete an item from storage.
        
        Args:
            item_id: Unique identifier for the item
            
        Returns:
            True if deleted, False if not found
            
        Raises:
            StorageError: If delete fails
        """
        pass
    
    @abstractmethod
    async def exists(self, item_id: str) -> bool:
        """
        Check if an item exists in storage.
        
        Args:
            item_id: Unique identifier for the item
            
        Returns:
            True if exists, False otherwise
        """
        pass
    
    @abstractmethod
    async def list_ids(self) -> List[str]:
        """
        List all item IDs in storage.
        
        Returns:
            List of item IDs
            
        Raises:
            StorageError: If listing fails
        """
        pass
    
    @abstractmethod
    async def clear(self) -> None:
        """
        Clear all items from storage.
        
        Raises:
            StorageError: If clear fails
        """
        pass
    
    def sanitize_id(self, item_id: str) -> str:
        """
        Sanitize an ID for safe use in file paths.
        
        Args:
            item_id: Raw ID
            
        Returns:
            Sanitized ID
            
        Raises:
            ValueError: If ID is invalid
        """
        if not item_id:
            raise ValueError("ID cannot be empty")
        
        # Remove path separators and parent directory references
        sanitized = item_id.replace('/', '_').replace('\\', '_')
        sanitized = sanitized.replace('..', '_')
        
        # Only allow alphanumeric, dash, underscore, dot
        import re
        sanitized = re.sub(r'[^a-zA-Z0-9_.-]', '', sanitized)
        
        if not sanitized:
            raise ValueError(f"Invalid ID: {item_id}")
        
        return sanitized