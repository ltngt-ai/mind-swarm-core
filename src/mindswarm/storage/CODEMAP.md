# Storage Infrastructure Code Map

## Overview
The storage module provides persistence abstractions for MindSwarm. It defines interfaces for storing and retrieving data while allowing different backend implementations.

## Architecture Decisions
- **Abstract Base Class**: BaseStorage defines the interface all storage implementations must follow
- **Async-First**: All storage operations are async for performance
- **Type Generic**: Storage classes are generic over schema types
- **ID Sanitization**: Built-in protection against path traversal attacks
- **Atomic Operations**: File operations use temp files for atomicity
- **Concurrent Safe**: Lock-based concurrency control

## Key Files

### base.py
- `StorageError` - Base exception for storage operations
- `BaseStorage[T]` - Abstract generic base class
  - `save()` - Save an item
  - `load()` - Load an item by ID
  - `delete()` - Delete an item
  - `exists()` - Check if item exists
  - `list_ids()` - List all item IDs
  - `clear()` - Remove all items
  - `sanitize_id()` - Clean IDs for safe file paths

### json_storage.py
- `JSONStorage[T]` - File-based JSON storage
  - Each item stored as separate JSON file
  - Atomic writes using temp files
  - Async lock for concurrency control
  - DateTime serialization support
  - `load_all()` - Bulk load all items

## Common Usage

### Basic Operations
```python
from mindswarm.storage import JSONStorage
from mindswarm.schemas import Task

# Create storage
storage = JSONStorage(Path("./data/tasks"))

# Save
task = Task(id="task123", ...)
await storage.save("task123", task)

# Load
loaded = await storage.load("task123", Task)

# Check existence
if await storage.exists("task123"):
    await storage.delete("task123")

# List all
task_ids = await storage.list_ids()
```

### Bulk Operations
```python
# Load all items
all_tasks = await storage.load_all(Task)

# Clear storage
await storage.clear()
```

## Storage Patterns

### Custom Storage Implementation
```python
from mindswarm.storage import BaseStorage

class MyStorage(BaseStorage[T]):
    async def save(self, item_id: str, item: T) -> None:
        # Custom save logic
        pass
    
    # Implement other required methods...
```

### Error Handling
```python
try:
    await storage.save("item123", item)
except StorageError as e:
    logger.error(f"Storage failed: {e}")
```

## Design Principles

1. **Backend Agnostic**: Interface doesn't assume file system
2. **Type Safe**: Generic types ensure schema consistency
3. **Async Throughout**: No blocking I/O operations
4. **Fail Fast**: Explicit errors rather than silent failures
5. **ID Safety**: Automatic sanitization prevents security issues

## Security Considerations

- IDs are sanitized to prevent path traversal
- File operations use atomic writes
- Concurrent access controlled via locks
- No direct file path exposure

## Extending Storage

To add a new storage backend:
1. Extend `BaseStorage[T]`
2. Implement all abstract methods
3. Handle serialization for your backend
4. Add appropriate error handling
5. Create tests following the pattern in `/tests/test_storage.py`

## Performance Notes

- JSONStorage uses separate files for each item (good for small datasets)
- Async operations allow concurrent access
- Lock ensures write consistency
- Consider different backends for large datasets

## Testing

See `/tests/test_storage.py` for comprehensive tests covering:
- CRUD operations
- Concurrent access
- Error conditions
- ID sanitization
- Bulk operations