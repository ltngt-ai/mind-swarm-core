# Mind-Swarm Storage Implementation Guide

## Quick Start Implementation

This guide provides practical implementation details for the new storage system, focusing on immediate needs and gradual migration.

## Core Storage Implementation

### 1. Storage Key and Metadata

```python
# src/mindswarm/storage/core.py
from enum import Enum
from typing import Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

class StorageScope(str, Enum):
    """Storage access scopes"""
    SYSTEM = "system"      # Global system data
    USER = "user"          # User-specific data
    PROJECT = "project"    # Project-specific data
    SHARED = "shared"      # Shared across projects

class StorageKey:
    """Fully qualified storage key with scope, namespace, and key"""

    def __init__(self, scope: StorageScope, namespace: str, key: str):
        self.scope = scope
        self.namespace = self._sanitize_path(namespace)
        self.key = self._sanitize_path(key)

    def _sanitize_path(self, path: str) -> str:
        """Prevent path traversal attacks"""
        # Remove any path separators and dangerous characters
        return path.replace("..", "").replace("/", "_").replace("\\", "_")

    @property
    def uri(self) -> str:
        """Get URI representation"""
        return f"{self.scope}://{self.namespace}/{self.key}"

    @property
    def file_path(self) -> str:
        """Get file system path for JSON backend"""
        return f"{self.scope}/{self.namespace}/{self.key}"

class StorageMetadata(BaseModel):
    """Metadata for stored items"""
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    created_by: str  # agent_id
    updated_by: str  # agent_id
    version: int = 1
    encrypted: bool = False
    tags: Dict[str, str] = Field(default_factory=dict)
```

### 2. Unified Storage Interface

```python
# src/mindswarm/storage/interface.py
from abc import ABC, abstractmethod
from typing import TypeVar, Type, Optional, List, Dict, Any
from pydantic import BaseModel

T = TypeVar('T', bound=BaseModel)

class IStorage(ABC):
    """Abstract storage interface - all backends must implement this"""

    @abstractmethod
    async def get(self, key: StorageKey, model: Type[T]) -> Optional[T]:
        """Retrieve and deserialize item from storage"""
        pass

    @abstractmethod
    async def put(self, key: StorageKey, data: T, agent_id: str, metadata: Optional[Dict[str, Any]] = None) -> StorageMetadata:
        """Serialize and store item"""
        pass

    @abstractmethod
    async def delete(self, key: StorageKey) -> bool:
        """Delete item from storage"""
        pass

    @abstractmethod
    async def exists(self, key: StorageKey) -> bool:
        """Check if item exists"""
        pass

    @abstractmethod
    async def list(self, scope: StorageScope, namespace: str, prefix: Optional[str] = None) -> List[StorageKey]:
        """List all keys in namespace"""
        pass
```

### 3. Enhanced JSON Storage Backend

```python
# src/mindswarm/storage/json_backend.py
import json
import asyncio
from pathlib import Path
from typing import Type, Optional, List, Dict, Any, TypeVar
from datetime import datetime
import aiofiles
from pydantic import BaseModel

from .interface import IStorage
from .core import StorageKey, StorageScope, StorageMetadata

T = TypeVar('T', bound=BaseModel)

class EnhancedJSONStorage(IStorage):
    """Enhanced JSON storage with metadata and versioning"""

    def __init__(self, base_path: Path):
        self.base_path = base_path
        self._lock = asyncio.Lock()
        self._init_directories()

    def _init_directories(self):
        """Create scope directories"""
        for scope in StorageScope:
            (self.base_path / scope.value).mkdir(parents=True, exist_ok=True)

    def _get_file_path(self, key: StorageKey) -> Path:
        """Get file path for a storage key"""
        return self.base_path / key.file_path

    def _get_metadata_path(self, key: StorageKey) -> Path:
        """Get metadata file path"""
        file_path = self._get_file_path(key)
        return file_path.parent / f".{file_path.name}.meta"

    async def get(self, key: StorageKey, model: Type[T]) -> Optional[T]:
        """Retrieve item from storage"""
        file_path = self._get_file_path(key)

        if not file_path.exists():
            return None

        try:
            async with aiofiles.open(file_path, 'r') as f:
                content = await f.read()
                data = json.loads(content)
                return model(**data)
        except Exception as e:
            logger.error(f"Failed to load {key.uri}: {e}")
            return None

    async def put(self, key: StorageKey, data: T, agent_id: str, metadata: Optional[Dict[str, Any]] = None) -> StorageMetadata:
        """Store item with metadata"""
        file_path = self._get_file_path(key)
        meta_path = self._get_metadata_path(key)

        # Ensure directory exists
        file_path.parent.mkdir(parents=True, exist_ok=True)

        # Load existing metadata if it exists
        existing_meta = None
        if meta_path.exists():
            async with aiofiles.open(meta_path, 'r') as f:
                existing_meta = StorageMetadata(**json.loads(await f.read()))

        # Create or update metadata
        if existing_meta:
            storage_meta = existing_meta.copy()
            storage_meta.updated_at = datetime.utcnow()
            storage_meta.updated_by = agent_id
            storage_meta.version += 1
        else:
            storage_meta = StorageMetadata(
                created_by=agent_id,
                updated_by=agent_id,
                **(metadata or {})
            )

        # Write data and metadata atomically
        async with self._lock:
            # Write data to temp file first
            temp_file = file_path.with_suffix('.tmp')
            async with aiofiles.open(temp_file, 'w') as f:
                await f.write(data.json(indent=2))

            # Write metadata to temp file
            temp_meta = meta_path.with_suffix('.tmp')
            async with aiofiles.open(temp_meta, 'w') as f:
                await f.write(storage_meta.json(indent=2))

            # Atomic rename
            temp_file.rename(file_path)
            temp_meta.rename(meta_path)

        return storage_meta

    async def delete(self, key: StorageKey) -> bool:
        """Delete item and metadata"""
        file_path = self._get_file_path(key)
        meta_path = self._get_metadata_path(key)

        deleted = False
        if file_path.exists():
            file_path.unlink()
            deleted = True

        if meta_path.exists():
            meta_path.unlink()

        return deleted

    async def exists(self, key: StorageKey) -> bool:
        """Check if item exists"""
        return self._get_file_path(key).exists()

    async def list(self, scope: StorageScope, namespace: str, prefix: Optional[str] = None) -> List[StorageKey]:
        """List all keys in namespace"""
        scope_path = self.base_path / scope.value / namespace

        if not scope_path.exists():
            return []

        keys = []
        for file_path in scope_path.glob("**/*.json"):
            # Skip metadata files
            if file_path.name.startswith("."):
                continue

            # Extract key from filename
            key_name = file_path.stem

            # Apply prefix filter if provided
            if prefix and not key_name.startswith(prefix):
                continue

            keys.append(StorageKey(scope, namespace, key_name))

        return sorted(keys, key=lambda k: k.key)
```

### 4. Storage Service with Access Control

```python
# src/mindswarm/storage/service.py
from typing import Type, Optional, List, Dict, Any, TypeVar
from pydantic import BaseModel

from .interface import IStorage
from .core import StorageKey, StorageScope, StorageMetadata
from .json_backend import EnhancedJSONStorage
from ..auth.permissions import check_storage_permission

T = TypeVar('T', bound=BaseModel)

class StorageService:
    """Storage service with access control and caching"""

    def __init__(self, backend: IStorage):
        self.backend = backend
        self._cache: Dict[str, Any] = {}  # Simple in-memory cache

    async def get(self, key: StorageKey, model: Type[T], agent_id: str) -> Optional[T]:
        """Get item with permission check"""
        # Check permissions
        if not await check_storage_permission(agent_id, key, "read"):
            raise PermissionError(f"Agent {agent_id} cannot read {key.uri}")

        # Check cache first
        cache_key = key.uri
        if cache_key in self._cache:
            return self._cache[cache_key]

        # Load from backend
        item = await self.backend.get(key, model)

        # Cache if found
        if item:
            self._cache[cache_key] = item

        return item

    async def put(self, key: StorageKey, data: T, agent_id: str, metadata: Optional[Dict[str, Any]] = None) -> StorageMetadata:
        """Store item with permission check"""
        # Check permissions
        if not await check_storage_permission(agent_id, key, "write"):
            raise PermissionError(f"Agent {agent_id} cannot write {key.uri}")

        # Store in backend
        storage_meta = await self.backend.put(key, data, agent_id, metadata)

        # Update cache
        self._cache[key.uri] = data

        # Audit log
        await self._audit_log("put", key, agent_id, storage_meta)

        return storage_meta

    async def delete(self, key: StorageKey, agent_id: str) -> bool:
        """Delete item with permission check"""
        # Check permissions
        if not await check_storage_permission(agent_id, key, "delete"):
            raise PermissionError(f"Agent {agent_id} cannot delete {key.uri}")

        # Delete from backend
        deleted = await self.backend.delete(key)

        # Remove from cache
        cache_key = key.uri
        if cache_key in self._cache:
            del self._cache[cache_key]

        # Audit log
        if deleted:
            await self._audit_log("delete", key, agent_id, None)

        return deleted

    async def _audit_log(self, action: str, key: StorageKey, agent_id: str, metadata: Optional[StorageMetadata]):
        """Log storage operations for audit trail"""
        # TODO: Implement audit logging
        pass
```

### 5. Tool Storage API

```python
# src/mindswarm/tools/tool_storage.py
from typing import Type, Optional, List, TypeVar, Dict, Any
from pydantic import BaseModel

from ..storage.core import StorageKey, StorageScope
from ..storage.service import StorageService
from ..core import get_logger

T = TypeVar('T', bound=BaseModel)
logger = get_logger(__name__)

class ToolStorage:
    """Simplified storage API for tools"""

    def __init__(self, agent_id: str, project_id: Optional[str], user_id: Optional[str], storage_service: StorageService):
        self.agent_id = agent_id
        self.project_id = project_id
        self.user_id = user_id
        self._storage = storage_service

    # Project storage methods
    async def get_project_data(self, namespace: str, key: str, model: Type[T]) -> Optional[T]:
        """Get data from project storage"""
        if not self.project_id:
            raise ValueError("No project context available")

        storage_key = StorageKey(
            StorageScope.PROJECT,
            f"{self.project_id}/{namespace}",
            key
        )

        return await self._storage.get(storage_key, model, self.agent_id)

    async def put_project_data(self, namespace: str, key: str, data: BaseModel) -> StorageMetadata:
        """Store data in project storage"""
        if not self.project_id:
            raise ValueError("No project context available")

        storage_key = StorageKey(
            StorageScope.PROJECT,
            f"{self.project_id}/{namespace}",
            key
        )

        return await self._storage.put(storage_key, data, self.agent_id)

    async def list_project_data(self, namespace: str, prefix: Optional[str] = None) -> List[str]:
        """List keys in project namespace"""
        if not self.project_id:
            raise ValueError("No project context available")

        keys = await self._storage.backend.list(
            StorageScope.PROJECT,
            f"{self.project_id}/{namespace}",
            prefix
        )

        return [k.key for k in keys]

    # User storage methods
    async def get_user_data(self, namespace: str, key: str, model: Type[T]) -> Optional[T]:
        """Get data from user storage"""
        if not self.user_id:
            raise ValueError("No user context available")

        storage_key = StorageKey(
            StorageScope.USER,
            f"{self.user_id}/{namespace}",
            key
        )

        return await self._storage.get(storage_key, model, self.agent_id)

    async def put_user_data(self, namespace: str, key: str, data: BaseModel) -> StorageMetadata:
        """Store data in user storage"""
        if not self.user_id:
            raise ValueError("No user context available")

        storage_key = StorageKey(
            StorageScope.USER,
            f"{self.user_id}/{namespace}",
            key
        )

        return await self._storage.put(storage_key, data, self.agent_id)

    # Agent state methods
    async def get_state(self, key: str, model: Type[T]) -> Optional[T]:
        """Get agent-specific state"""
        if not self.project_id:
            raise ValueError("No project context available")

        storage_key = StorageKey(
            StorageScope.PROJECT,
            f"{self.project_id}/agents/{self.agent_id}/state",
            key
        )

        return await self._storage.get(storage_key, model, self.agent_id)

    async def put_state(self, key: str, data: BaseModel) -> StorageMetadata:
        """Store agent-specific state"""
        if not self.project_id:
            raise ValueError("No project context available")

        storage_key = StorageKey(
            StorageScope.PROJECT,
            f"{self.project_id}/agents/{self.agent_id}/state",
            key
        )

        return await self._storage.put(storage_key, data, self.agent_id)

    # Convenience methods for common patterns
    async def get_task_data(self, task_id: str, model: Type[T]) -> Optional[T]:
        """Get task data"""
        return await self.get_project_data("tasks", task_id, model)

    async def put_task_data(self, task_id: str, data: BaseModel) -> StorageMetadata:
        """Store task data"""
        return await self.put_project_data("tasks", task_id, data)
```

### 6. Updated ToolContext

```python
# src/mindswarm/tools/tool_context.py (additions)
from .tool_storage import ToolStorage

@dataclass
class ToolContext:
    # ... existing fields ...

    @property
    def storage(self) -> ToolStorage:
        """Get storage interface for tools"""
        # Get storage service from registry
        from ..services.service_registry import get_service_registry
        from ..storage.service import StorageService

        storage_service = get_service_registry().get(StorageService)
        if not storage_service:
            raise RuntimeError("Storage service not available")

        return ToolStorage(
            agent_id=self.agent_id,
            project_id=self.project_id,
            user_id=self.user_id,
            storage_service=storage_service
        )
```

## Example Tool Implementations

### 1. Analysis Tool with Storage

```python
# tools/analysis/store_analysis.py
from typing import Any, Dict
from datetime import datetime
from pydantic import BaseModel

class AnalysisResult(BaseModel):
    timestamp: datetime
    summary: str
    metrics: Dict[str, float]
    recommendations: List[str]

async def execute_async(context: ToolContext, **kwargs: Any) -> Dict[str, Any]:
    """Store analysis results"""
    # Extract parameters
    analysis_type = kwargs.get("type", "general")
    summary = kwargs.get("summary", "")
    metrics = kwargs.get("metrics", {})
    recommendations = kwargs.get("recommendations", [])

    # Create analysis result
    result = AnalysisResult(
        timestamp=datetime.utcnow(),
        summary=summary,
        metrics=metrics,
        recommendations=recommendations
    )

    # Store in project storage
    metadata = await context.storage.put_project_data(
        namespace="analysis",
        key=f"{analysis_type}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
        data=result
    )

    # Also store as "latest" for quick access
    await context.storage.put_project_data(
        namespace="analysis",
        key=f"{analysis_type}_latest",
        data=result
    )

    return {
        "status": "success",
        "message": f"Analysis stored successfully",
        "version": metadata.version,
        "storage_key": f"{analysis_type}_latest"
    }
```

### 2. Configuration Tool

```python
# tools/config/manage_config.py
from typing import Any, Dict, Optional
from pydantic import BaseModel

class AgentConfig(BaseModel):
    enabled_features: List[str]
    preferences: Dict[str, Any]
    thresholds: Dict[str, float]

async def execute_async(context: ToolContext, **kwargs: Any) -> Dict[str, Any]:
    """Get or update agent configuration"""
    action = kwargs.get("action", "get")  # get, set, update

    if action == "get":
        # Retrieve current config
        config = await context.storage.get_state("config", AgentConfig)

        if not config:
            # Return default config
            config = AgentConfig(
                enabled_features=["auto_save", "notifications"],
                preferences={},
                thresholds={"confidence": 0.8, "timeout": 300}
            )

        return {
            "status": "success",
            "config": config.dict()
        }

    elif action == "set":
        # Set new config
        new_config = AgentConfig(**kwargs.get("config", {}))
        metadata = await context.storage.put_state("config", new_config)

        return {
            "status": "success",
            "message": "Configuration updated",
            "version": metadata.version
        }

    elif action == "update":
        # Update specific fields
        current = await context.storage.get_state("config", AgentConfig)
        if not current:
            current = AgentConfig(
                enabled_features=[],
                preferences={},
                thresholds={}
            )

        # Apply updates
        updates = kwargs.get("updates", {})
        if "enabled_features" in updates:
            current.enabled_features = updates["enabled_features"]
        if "preferences" in updates:
            current.preferences.update(updates["preferences"])
        if "thresholds" in updates:
            current.thresholds.update(updates["thresholds"])

        metadata = await context.storage.put_state("config", current)

        return {
            "status": "success",
            "message": "Configuration updated",
            "version": metadata.version,
            "config": current.dict()
        }
```

## Migration Examples

### Migrating Task Storage

```python
# Before (direct file access)
async def save_task(project_path: Path, task_id: str, task_data: dict):
    task_file = project_path / ".mindswarm" / "tasks" / f"{task_id}.json"
    task_file.parent.mkdir(parents=True, exist_ok=True)

    with open(task_file, 'w') as f:
        json.dump(task_data, f, indent=2)

# After (using storage API)
async def save_task(context: ToolContext, task_id: str, task_data: TaskModel):
    await context.storage.put_task_data(task_id, task_data)
```

### Migrating Agent Registry

```python
# Before (JSON file in project)
async def register_agent(project_path: Path, agent_id: str, agent_data: dict):
    registry_file = project_path / ".mindswarm" / "agents.json"

    if registry_file.exists():
        with open(registry_file, 'r') as f:
            registry = json.load(f)
    else:
        registry = {}

    registry[agent_id] = agent_data

    with open(registry_file, 'w') as f:
        json.dump(registry, f, indent=2)

# After (using storage API)
async def register_agent(context: ToolContext, agent_id: str, agent_data: AgentRegistration):
    await context.storage.put_project_data(
        namespace="registry/agents",
        key=agent_id,
        data=agent_data
    )
```

## Testing

```python
# tests/test_storage.py
import pytest
from pathlib import Path
from datetime import datetime

from mindswarm.storage.core import StorageKey, StorageScope
from mindswarm.storage.json_backend import EnhancedJSONStorage
from mindswarm.storage.service import StorageService

class TestModel(BaseModel):
    name: str
    value: int
    timestamp: datetime

@pytest.mark.asyncio
async def test_storage_roundtrip(tmp_path: Path):
    """Test basic storage operations"""
    # Create storage
    backend = EnhancedJSONStorage(tmp_path)
    service = StorageService(backend)

    # Create test data
    test_data = TestModel(
        name="test",
        value=42,
        timestamp=datetime.utcnow()
    )

    # Store data
    key = StorageKey(StorageScope.PROJECT, "test-project/data", "test-item")
    metadata = await service.put(key, test_data, "test-agent")

    assert metadata.created_by == "test-agent"
    assert metadata.version == 1

    # Retrieve data
    loaded = await service.get(key, TestModel, "test-agent")
    assert loaded is not None
    assert loaded.name == "test"
    assert loaded.value == 42

    # Update data
    test_data.value = 100
    metadata2 = await service.put(key, test_data, "test-agent")

    assert metadata2.version == 2
    assert metadata2.updated_by == "test-agent"

    # List items
    items = await backend.list(StorageScope.PROJECT, "test-project/data")
    assert len(items) == 1
    assert items[0].key == "test-item"
```

## Next Steps

1. **Implement Core Components** - Start with the basic interfaces and JSON backend
2. **Add to Service Registry** - Register StorageService for dependency injection
3. **Update ToolContext** - Add the storage property
4. **Create Migration Script** - Automated migration of existing data
5. **Update Tools Gradually** - Migrate tools one by one with backward compatibility
6. **Add Storage Management Tools** - Tools for backup, restore, and data management
7. **Implement Advanced Features** - Caching, encryption, audit trails

This implementation provides a solid foundation that can be extended as needed while maintaining backward compatibility during the migration period.
