# Storage and Persistence API

This document details the storage service API in Mind-Swarm, including how runtime agents can persist data, manage state, and interact with the storage system.

## Overview

Mind-Swarm provides a unified storage service with:

- **User Isolation**: Each user's data is completely isolated
- **Scope-based Organization**: Data organized by scope (system, user, subspace, agent)
- **Multiple Backends**: JSON files for development, SQLite for production
- **Async Operations**: All storage operations are asynchronous
- **Automatic Serialization**: Handles complex Python objects transparently

## Storage Architecture

```
┌─────────────────────────────────────────────────┐
│              Storage Service API                 │
│         (Unified Interface for Agents)           │
└─────────────────────────────────────────────────┘
                        │
        ┌───────────────┼───────────────┐
        ▼               ▼               ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────┐
│ JSON Backend │ │SQLite Backend│ │Future Backend│
│    (Dev)     │ │   (Prod)     │ │   (Cloud)    │
└──────────────┘ └──────────────┘ └──────────────┘
```

## Core API

### Getting the Storage Service

```python
from mind_swarm.storage.service import get_storage_service

# Get the global storage service instance
storage = get_storage_service()
```

### Basic Operations

#### Store Data

```python
# Store any JSON-serializable data
await storage.put(
    scope="agent",
    key="preferences",
    value={
        "theme": "dark",
        "language": "en",
        "notifications": True
    }
)

# Store with nested keys
await storage.put(
    scope="agent",
    key="analysis/results/2024-01-15",
    value={"score": 0.95, "data": [...]}
)
```

#### Retrieve Data

```python
# Get data by key
data = await storage.get("agent", "preferences")
if data:
    preferences = data["value"]
    print(f"Theme: {preferences['theme']}")

# Returns None if key doesn't exist
missing = await storage.get("agent", "nonexistent")
assert missing is None
```

#### Delete Data

```python
# Delete specific key
await storage.delete("agent", "old_data")

# Delete with nested path
await storage.delete("agent", "analysis/results/2023-12-01")
```

#### List Keys

```python
# List all keys in a scope
keys = await storage.list_keys("agent")
# Returns: ["preferences", "analysis/results/2024-01-15", ...]

# List with prefix filtering
analysis_keys = await storage.list_keys(
    scope="agent",
    prefix="analysis/"
)
# Returns: ["analysis/results/2024-01-15", "analysis/config", ...]
```

## Storage Scopes

Data is organized into scopes that determine access patterns:

### 1. System Scope
```python
# System-wide data (requires special permissions)
await storage.put("system", "maintenance_mode", {"enabled": False})
```

### 2. User Scope
```python
# User-level data (shared across all user's agents)
await storage.put("user", "api_keys", {
    "github": "token_here",
    "openai": "key_here"
})
```

### 3. Subspace Scope
```python
# Subspace-level data (shared within subspace)
await storage.put("subspace", "project_config", {
    "name": "Research Project",
    "deadline": "2024-06-01"
})
```

### 4. Agent Scope
```python
# Agent-specific data (private to agent)
await storage.put("agent", "state", {
    "current_task": "analyzing",
    "progress": 0.6
})
```

## Advanced Features

### 1. Hierarchical Keys

Organize data with path-like keys:

```python
# Store analysis results by date
await storage.put(
    scope="agent",
    key="analysis/2024/01/15/results",
    value={"data": analysis_data}
)

# List all January analyses
jan_keys = await storage.list_keys(
    scope="agent",
    prefix="analysis/2024/01/"
)
```

### 2. Atomic Updates

```python
# Get current value
current = await storage.get("agent", "counter")
if current:
    count = current["value"]["count"]
else:
    count = 0

# Update atomically
await storage.put(
    scope="agent",
    key="counter",
    value={"count": count + 1}
)
```

### 3. Batch Operations

```python
# Store multiple items efficiently
items = [
    ("config", {"setting1": "value1"}),
    ("state", {"status": "active"}),
    ("cache", {"data": cached_data})
]

for key, value in items:
    await storage.put("agent", key, value)

# Retrieve multiple items
keys_to_get = ["config", "state", "cache"]
results = {}
for key in keys_to_get:
    data = await storage.get("agent", key)
    if data:
        results[key] = data["value"]
```

### 4. Metadata Storage

Store metadata alongside your data:

```python
# Store with metadata
await storage.put(
    scope="agent",
    key="document",
    value={
        "content": document_text,
        "metadata": {
            "created_at": datetime.now().isoformat(),
            "version": "1.0",
            "author": agent_id
        }
    }
)
```

## Storage Patterns

### 1. Configuration Management

```python
class AgentConfig:
    def __init__(self, storage, agent_id):
        self.storage = storage
        self.agent_id = agent_id
        self.config_key = f"{agent_id}/config"

    async def load(self) -> dict:
        """Load agent configuration."""
        data = await self.storage.get("agent", self.config_key)
        if data:
            return data["value"]

        # Return defaults if no config exists
        return {
            "max_iterations": 50,
            "temperature": 0.7,
            "tools_enabled": True
        }

    async def save(self, config: dict) -> None:
        """Save agent configuration."""
        await self.storage.put("agent", self.config_key, config)

    async def update(self, **kwargs) -> None:
        """Update specific configuration values."""
        config = await self.load()
        config.update(kwargs)
        await self.save(config)
```

### 2. State Persistence

```python
class AgentState:
    def __init__(self, storage, agent_id):
        self.storage = storage
        self.agent_id = agent_id
        self.state_key = f"{agent_id}/state"

    async def checkpoint(self, state_data: dict) -> None:
        """Save current state as checkpoint."""
        timestamp = datetime.now().isoformat()

        # Save current state
        await self.storage.put(
            scope="agent",
            key=self.state_key,
            value={
                "timestamp": timestamp,
                "data": state_data
            }
        )

        # Save timestamped backup
        await self.storage.put(
            scope="agent",
            key=f"{self.agent_id}/checkpoints/{timestamp}",
            value=state_data
        )

    async def restore(self, timestamp: str = None) -> dict:
        """Restore state from checkpoint."""
        if timestamp:
            # Restore specific checkpoint
            key = f"{self.agent_id}/checkpoints/{timestamp}"
        else:
            # Restore latest state
            key = self.state_key

        data = await self.storage.get("agent", key)
        return data["value"] if data else None
```

### 3. Cache Implementation

```python
class AgentCache:
    def __init__(self, storage, agent_id, ttl_seconds=3600):
        self.storage = storage
        self.agent_id = agent_id
        self.ttl = ttl_seconds

    async def get(self, cache_key: str) -> Any:
        """Get cached value if not expired."""
        data = await self.storage.get(
            scope="agent",
            key=f"{self.agent_id}/cache/{cache_key}"
        )

        if not data:
            return None

        cached = data["value"]
        timestamp = datetime.fromisoformat(cached["timestamp"])

        # Check if expired
        if (datetime.now() - timestamp).total_seconds() > self.ttl:
            # Clean up expired cache
            await self.storage.delete(
                scope="agent",
                key=f"{self.agent_id}/cache/{cache_key}"
            )
            return None

        return cached["data"]

    async def set(self, cache_key: str, value: Any) -> None:
        """Cache a value with TTL."""
        await self.storage.put(
            scope="agent",
            key=f"{self.agent_id}/cache/{cache_key}",
            value={
                "timestamp": datetime.now().isoformat(),
                "data": value
            }
        )
```

### 4. Journal/Log Storage

```python
class AgentJournal:
    def __init__(self, storage, agent_id):
        self.storage = storage
        self.agent_id = agent_id

    async def log_entry(self, entry_type: str, content: dict) -> None:
        """Add a journal entry."""
        timestamp = datetime.now().isoformat()
        entry_id = f"{timestamp}_{uuid.uuid4().hex[:8]}"

        await self.storage.put(
            scope="agent",
            key=f"{self.agent_id}/journal/{entry_id}",
            value={
                "timestamp": timestamp,
                "type": entry_type,
                "content": content
            }
        )

    async def get_entries(
        self,
        start_date: datetime = None,
        end_date: datetime = None,
        entry_type: str = None
    ) -> list[dict]:
        """Retrieve journal entries with filtering."""
        # List all journal entries
        keys = await self.storage.list_keys(
            scope="agent",
            prefix=f"{self.agent_id}/journal/"
        )

        entries = []
        for key in sorted(keys):
            data = await self.storage.get("agent", key)
            if data:
                entry = data["value"]

                # Apply filters
                entry_time = datetime.fromisoformat(entry["timestamp"])

                if start_date and entry_time < start_date:
                    continue
                if end_date and entry_time > end_date:
                    continue
                if entry_type and entry["type"] != entry_type:
                    continue

                entries.append(entry)

        return entries
```

## Security Considerations

### 1. Automatic User Isolation

The storage service automatically isolates data by user:

```python
# Agent A (user1) stores data
await storage.put("agent", "secret", {"key": "value1"})

# Agent B (user2) can't see it
data = await storage.get("agent", "secret")
# data is None or different value
```

### 2. Scope Validation

```python
# Only certain scopes are allowed
valid_scopes = ["system", "user", "subspace", "agent"]

# Invalid scope raises error
try:
    await storage.put("invalid_scope", "key", {})
except ValueError as e:
    print(f"Invalid scope: {e}")
```

### 3. Key Sanitization

```python
# Keys are sanitized to prevent directory traversal
# These are all safe:
await storage.put("agent", "../../../etc/passwd", {})  # Sanitized
await storage.put("agent", "data/../../secret", {})    # Sanitized
```

## Backend-Specific Features

### JSON Backend (Development)

- Simple file-based storage
- Human-readable JSON files
- Easy debugging and inspection
- Located in `data/storage/{user_id}/`

### SQLite Backend (Production)

- ACID compliance
- Better performance for large datasets
- Concurrent access support
- Encryption support (if configured)
- Located in `data/storage/{user_id}/mindswarm.db`

## Performance Tips

### 1. Use Appropriate Keys

```python
# Good: Hierarchical keys for organization
await storage.put("agent", "tasks/2024/01/15/task-123", task_data)

# Bad: Everything at root level
await storage.put("agent", "task_20240115_123", task_data)
```

### 2. Batch Related Operations

```python
# Good: Batch related reads
config = await storage.get("agent", "config")
state = await storage.get("agent", "state")
cache = await storage.get("agent", "cache")

# Process all together
process_agent_data(config, state, cache)
```

### 3. Clean Up Old Data

```python
# Periodically clean up old data
async def cleanup_old_cache(days_to_keep=7):
    cutoff = datetime.now() - timedelta(days=days_to_keep)

    # List all cache keys
    keys = await storage.list_keys(
        scope="agent",
        prefix=f"{agent_id}/cache/"
    )

    for key in keys:
        data = await storage.get("agent", key)
        if data:
            timestamp = datetime.fromisoformat(
                data["value"]["timestamp"]
            )
            if timestamp < cutoff:
                await storage.delete("agent", key)
```

### 4. Avoid Large Values

```python
# For large data, store references
if len(large_data) > 1_000_000:  # 1MB
    # Store data in chunks or external storage
    chunk_id = str(uuid.uuid4())

    # Store reference
    await storage.put(
        scope="agent",
        key="large_data_ref",
        value={
            "type": "chunked",
            "chunk_id": chunk_id,
            "size": len(large_data)
        }
    )

    # Store chunks separately
    # ...
```

## Error Handling

### Common Errors

```python
try:
    await storage.put("agent", "data", value)
except StorageError as e:
    # Handle storage-specific errors
    logger.error(f"Storage error: {e}")
except Exception as e:
    # Handle unexpected errors
    logger.error(f"Unexpected error: {e}")
```

### Storage Availability

```python
# Check if storage is available
try:
    # Simple health check
    await storage.put("agent", ".health_check", {"ok": True})
    await storage.delete("agent", ".health_check")
    storage_healthy = True
except Exception:
    storage_healthy = False
    logger.warning("Storage service unavailable")
```

## Testing Storage Code

### Unit Testing

```python
import pytest
from mind_swarm.storage.service import get_storage_service

@pytest.fixture
async def storage():
    # Use in-memory storage for tests
    storage = get_storage_service()
    # Configure for test isolation
    yield storage
    # Cleanup after test

async def test_store_retrieve(storage):
    # Store data
    await storage.put("agent", "test_key", {"value": 42})

    # Retrieve data
    data = await storage.get("agent", "test_key")
    assert data is not None
    assert data["value"]["value"] == 42

async def test_delete(storage):
    # Store then delete
    await storage.put("agent", "temp", {"data": "test"})
    await storage.delete("agent", "temp")

    # Verify deleted
    data = await storage.get("agent", "temp")
    assert data is None
```

### Integration Testing

```python
async def test_agent_state_persistence(agent_manager, storage):
    # Create agent
    agent = await agent_manager.create_agent("test-agent", "system")

    # Store agent state
    await storage.put(
        scope="agent",
        key=f"{agent.id}/state",
        value={"task": "processing", "step": 3}
    )

    # Simulate restart
    agent_restored = await agent_manager.get_agent(agent.id)

    # Verify state persisted
    state = await storage.get("agent", f"{agent.id}/state")
    assert state["value"]["task"] == "processing"
    assert state["value"]["step"] == 3
```

## Summary

The Mind-Swarm storage service provides:

1. **Simple API**: Just put(), get(), delete(), list_keys()
2. **Automatic Isolation**: User data is always separated
3. **Flexible Organization**: Use scopes and hierarchical keys
4. **Backend Agnostic**: Same API regardless of storage backend
5. **Async Operations**: All operations are non-blocking
6. **Type Safety**: Automatic serialization of Python objects

Key principles:
- Use appropriate scopes for data visibility
- Organize with hierarchical keys
- Clean up old data periodically
- Handle errors gracefully
- Test storage code thoroughly
- Don't store sensitive data unencrypted
