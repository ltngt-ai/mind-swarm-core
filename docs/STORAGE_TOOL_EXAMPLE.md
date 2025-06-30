# Storage Tool Example

Here's an example tool that demonstrates the new storage API:

```python
# tools/storage/store_data.py
from typing import Any, Dict
from datetime import datetime
from pydantic import BaseModel

class StoredData(BaseModel):
    timestamp: datetime
    content: str
    metadata: Dict[str, Any]

async def execute_async(context: ToolContext, **kwargs: Any) -> Dict[str, Any]:
    """Store data using the new storage API."""

    # Get parameters
    namespace = kwargs.get("namespace", "general")
    key = kwargs.get("key")
    content = kwargs.get("content", "")
    metadata = kwargs.get("metadata", {})

    if not key:
        return {
            "status": "error",
            "message": "Key is required"
        }

    # Create data object
    data = StoredData(
        timestamp=datetime.utcnow(),
        content=content,
        metadata=metadata
    )

    try:
        # Store using the simple storage API
        storage_meta = await context.storage.put_project_data(
            namespace=namespace,
            key=key,
            data=data
        )

        return {
            "status": "success",
            "message": f"Data stored successfully at {namespace}/{key}",
            "version": storage_meta.version,
            "created_at": storage_meta.created_at.isoformat()
        }

    except Exception as e:
        return {
            "status": "error",
            "message": f"Failed to store data: {str(e)}"
        }
```

## Usage Examples

### Store Analysis Results
```python
await context.storage.put_project_data(
    namespace="analysis",
    key="latest_performance",
    data=PerformanceAnalysis(
        cpu_usage=45.2,
        memory_usage=60.1,
        recommendations=["Optimize query", "Add caching"]
    )
)
```

### Store Agent Configuration
```python
await context.storage.put_state(
    key="preferences",
    data=AgentPreferences(
        auto_save=True,
        notification_level="info",
        max_iterations=100
    )
)
```

### Store User Secrets
```python
await context.storage.put_secret("github_token", "ghp_xxxxxxxxxxxx")
```

### List and Retrieve Data
```python
# List all analysis reports
reports = await context.storage.list_project_data("analysis")

# Get specific report
latest = await context.storage.get_project_data(
    "analysis",
    "latest_performance",
    PerformanceAnalysis
)
```
