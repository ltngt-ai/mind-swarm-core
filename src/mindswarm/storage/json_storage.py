"""
JSON-based storage implementation.

Provides simple file-based storage using JSON format.
"""

import json
import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional, TypeVar
from datetime import datetime

from .base import BaseStorage, StorageError
from ..schemas.base import BaseSchema
from ..core import get_logger

logger = get_logger(__name__)

T = TypeVar('T', bound=BaseSchema)


class DateTimeEncoder(json.JSONEncoder):
    """JSON encoder that handles datetime objects."""
    
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


class JSONStorage(BaseStorage[T]):
    """
    Simple JSON file storage implementation.
    
    Each item is stored as a separate JSON file.
    """
    
    def __init__(self, storage_path: Path, extension: str = ".json"):
        """
        Initialize JSON storage.
        
        Args:
            storage_path: Path to storage directory
            extension: File extension to use (default: .json)
        """
        super().__init__(storage_path)
        self.extension = extension
        self._lock = asyncio.Lock()
    
    def _get_file_path(self, item_id: str) -> Path:
        """Get file path for an item."""
        safe_id = self.sanitize_id(item_id)
        return self.storage_path / f"{safe_id}{self.extension}"
    
    async def save(self, item_id: str, item: T) -> None:
        """Save an item to storage."""
        try:
            file_path = self._get_file_path(item_id)
            data = item.to_json_dict()
            
            async with self._lock:
                # Write to temporary file first
                temp_path = file_path.with_suffix(f"{self.extension}.tmp")
                temp_path.write_text(
                    json.dumps(data, cls=DateTimeEncoder, indent=2)
                )
                # Atomic rename
                temp_path.replace(file_path)
                
            logger.debug(f"Saved item {item_id} to {file_path}")
            
        except Exception as e:
            logger.error(f"Failed to save item {item_id}: {e}")
            raise StorageError(f"Failed to save item: {e}") from e
    
    async def load(self, item_id: str, item_class: type[T]) -> Optional[T]:
        """Load an item from storage."""
        try:
            file_path = self._get_file_path(item_id)
            
            if not file_path.exists():
                return None
            
            async with self._lock:
                data = json.loads(file_path.read_text())
            
            item = item_class.from_dict(data)
            logger.debug(f"Loaded item {item_id} from {file_path}")
            return item
            
        except FileNotFoundError:
            return None
        except Exception as e:
            logger.error(f"Failed to load item {item_id}: {e}")
            raise StorageError(f"Failed to load item: {e}") from e
    
    async def delete(self, item_id: str) -> bool:
        """Delete an item from storage."""
        try:
            file_path = self._get_file_path(item_id)
            
            if not file_path.exists():
                return False
            
            async with self._lock:
                file_path.unlink()
            
            logger.debug(f"Deleted item {item_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to delete item {item_id}: {e}")
            raise StorageError(f"Failed to delete item: {e}") from e
    
    async def exists(self, item_id: str) -> bool:
        """Check if an item exists."""
        try:
            file_path = self._get_file_path(item_id)
            return file_path.exists()
        except Exception:
            return False
    
    async def list_ids(self) -> List[str]:
        """List all item IDs."""
        try:
            ids = []
            for file_path in self.storage_path.glob(f"*{self.extension}"):
                if file_path.is_file():
                    # Remove extension to get ID
                    item_id = file_path.stem
                    ids.append(item_id)
            return sorted(ids)
            
        except Exception as e:
            logger.error(f"Failed to list items: {e}")
            raise StorageError(f"Failed to list items: {e}") from e
    
    async def clear(self) -> None:
        """Clear all items from storage."""
        try:
            async with self._lock:
                for file_path in self.storage_path.glob(f"*{self.extension}"):
                    if file_path.is_file():
                        file_path.unlink()
            
            logger.info("Cleared all items from storage")
            
        except Exception as e:
            logger.error(f"Failed to clear storage: {e}")
            raise StorageError(f"Failed to clear storage: {e}") from e
    
    async def load_all(self, item_class: type[T]) -> Dict[str, T]:
        """
        Load all items from storage.
        
        Args:
            item_class: Class to instantiate items
            
        Returns:
            Dictionary mapping IDs to items
        """
        items = {}
        for item_id in await self.list_ids():
            item = await self.load(item_id, item_class)
            if item:
                items[item_id] = item
        return items