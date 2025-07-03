# Mind-Swarm Storage System Design

## Overview

This document outlines a comprehensive redesign of the Mind-Swarm storage system to address current issues and provide a clean, secure, and extensible storage API for all components, especially tools in the runtime.

## Current Issues

1. **Fragmented Storage**: Multiple storage implementations (JSON files, SQLite, hardcoded data) with inconsistent interfaces
2. **Direct File Access**: Tools directly manipulate files instead of using a unified API
3. **Security Gaps**: No encryption at rest, limited access control, no audit trails
4. **No Clear Hierarchy**: Unclear separation between system, user, and project storage
5. **Missing Features**: No versioning, migration support, or backup capabilities
6. **Performance Issues**: No caching layer, inefficient bulk operations

## Design Principles

1. **Agent-First**: Storage operations should be tool-based, not direct API endpoints
2. **Layered Architecture**: Clear separation of concerns with pluggable backends
3. **Security by Default**: Encryption, access control, and audit trails built-in
4. **Type Safety**: Strong typing with Pydantic models throughout
5. **Async Throughout**: Non-blocking I/O for all operations
6. **Simple Tool API**: Easy-to-use interface for runtime tools

## Architecture

### Storage Hierarchy

```
┌─────────────────────────────────────────────────────────────┐
│                     Storage API Layer                        │
│  (Unified interface for all storage operations)             │
├─────────────────────────────────────────────────────────────┤
│                    Storage Service Layer                     │
│  (Business logic, validation, access control)               │
├─────────────────────────────────────────────────────────────┤
│                    Storage Backend Layer                     │
│  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐          │
│  │    JSON     │ │   SQLite    │ │   Redis     │          │
│  │   Backend   │ │   Backend   │ │  Backend    │          │
│  └─────────────┘ └─────────────┘ └─────────────┘          │
└─────────────────────────────────────────────────────────────┘
```

### Storage Scopes

1. **System Storage** (`system://`)
   - Global configuration
   - Model registrations
   - System-wide settings
   - Access: Admin agents only

2. **User Storage** (`user://`)
   - User preferences
   - API keys and credentials (encrypted)
   - Personal settings
   - Access: User and their agents

3. **Project Storage** (`project://`)
   - Project-specific data
   - Agent states
   - Task data
   - Knowledge packs
   - Access: Project agents

4. **Shared Storage** (`shared://`)
   - Cross-project data
   - Shared knowledge
   - Common resources
   - Access: Configurable

## Storage API Design

### Core Storage Interface

```python
from typing import Protocol, TypeVar, Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel

T = TypeVar('T', bound=BaseModel)

class StorageScope(str, Enum):
    SYSTEM = "system"
    USER = "user"
    PROJECT = "project"
    SHARED = "shared"

class StorageKey:
    """Fully qualified storage key"""
    def __init__(self, scope: StorageScope, namespace: str, key: str):
        self.scope = scope
        self.namespace = namespace
        self.key = key

    @property
    def uri(self) -> str:
        return f"{self.scope}://{self.namespace}/{self.key}"

class StorageMetadata(BaseModel):
    created_at: datetime
    updated_at: datetime
    created_by: str  # agent_id
    updated_by: str  # agent_id
    version: int
    tags: Dict[str, str] = {}
    encrypted: bool = False

class StorageItem(BaseModel):
    key: StorageKey
    data: Any
    metadata: StorageMetadata

class IStorage(Protocol):
    """Core storage interface"""

    async def get(self, key: StorageKey, model: Type[T]) -> Optional[T]:
        """Retrieve item from storage"""
        ...

    async def put(self, key: StorageKey, data: T, metadata: Optional[Dict[str, Any]] = None) -> StorageMetadata:
        """Store item"""
        ...

    async def delete(self, key: StorageKey) -> bool:
        """Delete item"""
        ...

    async def exists(self, key: StorageKey) -> bool:
        """Check if item exists"""
        ...

    async def list(self, scope: StorageScope, namespace: str, prefix: Optional[str] = None) -> List[StorageKey]:
        """List items in namespace"""
        ...

    async def query(self, scope: StorageScope, namespace: str, filters: Dict[str, Any]) -> List[StorageItem]:
        """Query items by metadata"""
        ...
```

### Tool Storage API

Tools access storage through a simplified API on the ToolContext:

```python
class ToolContext:
    # ... existing fields ...

    @property
    def storage(self) -> ToolStorage:
        """Get storage interface for tools"""
        return ToolStorage(
            agent_id=self.agent_id,
            project_id=self.project_id,
            user_id=self.user_id
        )

class ToolStorage:
    """Simplified storage API for tools"""

    def __init__(self, agent_id: str, project_id: Optional[str], user_id: Optional[str]):
        self._agent_id = agent_id
        self._project_id = project_id
        self._user_id = user_id
        self._storage = get_storage_service()

    # Project storage shortcuts
    async def get_project_data(self, namespace: str, key: str, model: Type[T]) -> Optional[T]:
        """Get data from project storage"""
        if not self._project_id:
            raise ValueError("No project context")
        storage_key = StorageKey(StorageScope.PROJECT, f"{self._project_id}/{namespace}", key)
        return await self._storage.get(storage_key, model)

    async def put_project_data(self, namespace: str, key: str, data: BaseModel) -> StorageMetadata:
        """Store data in project storage"""
        if not self._project_id:
            raise ValueError("No project context")
        storage_key = StorageKey(StorageScope.PROJECT, f"{self._project_id}/{namespace}", key)
        return await self._storage.put(storage_key, data)

    # User storage shortcuts
    async def get_user_secret(self, key: str) -> Optional[str]:
        """Get encrypted user secret"""
        if not self._user_id:
            raise ValueError("No user context")
        storage_key = StorageKey(StorageScope.USER, f"{self._user_id}/secrets", key)
        item = await self._storage.get(storage_key, SecretModel)
        return item.value if item else None

    async def put_user_secret(self, key: str, value: str) -> StorageMetadata:
        """Store encrypted user secret"""
        if not self._user_id:
            raise ValueError("No user context")
        storage_key = StorageKey(StorageScope.USER, f"{self._user_id}/secrets", key)
        return await self._storage.put(storage_key, SecretModel(value=value), {"encrypted": True})

    # Convenience methods
    async def get_agent_state(self, key: str, model: Type[T]) -> Optional[T]:
        """Get agent-specific state"""
        storage_key = StorageKey(StorageScope.PROJECT, f"{self._project_id}/agents/{self._agent_id}", key)
        return await self._storage.get(storage_key, model)

    async def put_agent_state(self, key: str, data: BaseModel) -> StorageMetadata:
        """Store agent-specific state"""
        storage_key = StorageKey(StorageScope.PROJECT, f"{self._project_id}/agents/{self._agent_id}", key)
        return await self._storage.put(storage_key, data)
```

## Storage Features

### 1. Security Features

- **Encryption at Rest**: Automatic encryption for sensitive data (secrets, API keys)
- **Access Control**: Role-based access control at storage level
- **Audit Trail**: All operations logged with actor and timestamp
- **Key Rotation**: Support for rotating encryption keys

### 2. Data Management

- **Versioning**: Optional versioning for critical data
- **Migrations**: Schema migration support
- **Backup/Restore**: Built-in backup capabilities
- **Import/Export**: Data portability

### 3. Performance

- **Caching Layer**: Redis-based caching for frequently accessed data
- **Bulk Operations**: Efficient batch read/write
- **Lazy Loading**: Load data only when needed
- **Connection Pooling**: Reuse database connections

### 4. Developer Experience

- **Type Safety**: Full typing with Pydantic models
- **Validation**: Automatic schema validation
- **Error Handling**: Clear, actionable error messages
- **Testing Support**: In-memory backend for tests

## Implementation Plan

### Phase 1: Core Infrastructure (Week 1)
1. Implement base storage interfaces and types
2. Create storage service with access control
3. Implement JSON and SQLite backends
4. Add encryption support for sensitive data

### Phase 2: Tool Integration (Week 2)
1. Add storage property to ToolContext
2. Implement ToolStorage convenience API
3. Create migration tools for existing data
4. Update documentation

### Phase 3: Migration (Week 3)
1. Migrate existing storage classes to new system
2. Update all tools to use new API
3. Implement data migration scripts
4. Test thoroughly

### Phase 4: Advanced Features (Week 4)
1. Add Redis caching layer
2. Implement audit trail system
3. Add backup/restore capabilities
4. Performance optimization

## Migration Strategy

### Step 1: Parallel Implementation
- New storage system runs alongside existing
- Read from both, write to new
- Verify data consistency

### Step 2: Tool Migration
- Update tools one by one
- Provide compatibility layer
- Extensive testing

### Step 3: Data Migration
- Automated scripts to migrate existing data
- Preserve all metadata
- Verify data integrity

### Step 4: Cleanup
- Remove old storage code
- Update all documentation
- Final testing

## Example Tool Usage

```python
# In a tool implementation
async def execute_async(context: ToolContext, **kwargs: Any) -> Dict[str, Any]:
    # Store project data
    await context.storage.put_project_data(
        namespace="analysis",
        key="latest_report",
        data=AnalysisReport(
            summary="System healthy",
            details={"cpu": 45, "memory": 60}
        )
    )

    # Get user secret
    api_key = await context.storage.get_user_secret("github_token")

    # Store agent state
    await context.storage.put_agent_state(
        key="last_run",
        data=AgentState(
            timestamp=datetime.now(),
            status="completed"
        )
    )

    # Query data
    all_reports = await context.storage.list_project_data("analysis")

    return {"status": "success", "reports_count": len(all_reports)}
```

## Storage Tools

New tools to be added for storage management:

1. **store_data** - Store data in specified scope
2. **retrieve_data** - Retrieve data by key
3. **list_storage** - List items in namespace
4. **delete_data** - Delete stored data
5. **backup_project** - Backup project data
6. **manage_secrets** - Manage encrypted secrets

## Security Considerations

1. **Principle of Least Privilege**: Agents only access their authorized scopes
2. **Encryption**: All sensitive data encrypted with AES-256
3. **Key Management**: Secure key storage with rotation support
4. **Audit Logging**: Complete audit trail for compliance
5. **Input Validation**: Strict validation of all inputs
6. **Path Traversal Protection**: Sanitize all keys and paths

## Performance Targets

- Single item read: < 10ms (cached), < 50ms (uncached)
- Single item write: < 100ms
- Bulk operations: 1000 items/second
- Query operations: < 200ms for typical queries
- Cache hit rate: > 80% for frequently accessed data

## Conclusion

This storage redesign provides a clean, secure, and performant foundation for Mind-Swarm's data persistence needs. The layered architecture allows for future extensibility while the simple tool API ensures ease of use for agent developers.

The focus on security, type safety, and agent-first design aligns with Mind-Swarm's core principles while addressing all identified issues in the current implementation.
