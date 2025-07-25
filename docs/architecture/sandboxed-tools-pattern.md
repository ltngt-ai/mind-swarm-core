# Sandboxed Tools Pattern

## The Challenge

Tools need MBrainState for:
- Logging to journal
- Task management
- State transitions
- Accessing agent context

But MBrainState cannot cross the sandbox boundary because:
- It's not JSON serializable
- It contains complex objects and callbacks
- Security: We don't want full state access in sandbox

## The Solution: Two-Part Tools

### Pattern 1: Wrapper Functions (Recommended)

```python
# In tool file (runs in sandbox)
async def read_file_sandboxed(path: str) -> dict:
    """Pure function that runs in sandbox."""
    try:
        content = Path(path).read_text()
        return {
            "success": True,
            "content": content,
            "bytes_read": len(content)
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }

# In agent's tool registry (runs in host)
async def read_file(mbrain: MBrainState, path: str) -> str:
    """Wrapper that handles MBrainState interactions."""
    # Execute in sandbox
    result = await execute_tool_sandboxed(
        agent_id=mbrain.agent_id,
        subspace_name=mbrain.subspace_name,
        subspace_path=get_subspace_path(mbrain),
        user_id=mbrain.agent_context.get('user_id'),
        tool_module="filesystem",
        tool_function="read_file_sandboxed",
        args={"path": path}
    )

    # Handle MBrainState operations
    if result["success"]:
        mbrain.journal.log(f"Read file: {path} ({result['bytes_read']} bytes)")
        return result["content"]
    else:
        mbrain.journal.log(f"Failed to read {path}: {result['error']}")
        return f"Error: {result['error']}"
```

### Pattern 2: Result Interpretation

Tools return structured results that indicate desired state changes:

```python
# Sandbox tool returns instructions
async def process_data_sandboxed(data: str) -> dict:
    result = process(data)
    return {
        "success": True,
        "result": result,
        "journal_entries": [
            "Started processing",
            f"Processed {len(data)} bytes",
            "Completed successfully"
        ],
        "transition": "report_results" if result else None
    }

# Host interprets and applies
result = await execute_sandboxed(...)
for entry in result.get("journal_entries", []):
    mbrain.journal.log(entry)
if result.get("transition"):
    mbrain.transition(result["transition"])
```

## Migration Strategy

### Phase 1: Simple Tools
Tools that only need logging:
- Filesystem operations
- Data processing
- Calculations

### Phase 2: Complex Tools
Tools that need state transitions:
- Git operations (may need to transition on errors)
- Network operations
- Long-running tasks

### Phase 3: Interactive Tools
Tools that need back-and-forth:
- User interactions
- Multi-step processes
- Conditional logic

## Best Practices

1. **Keep sandbox functions pure**: No side effects outside filesystem
2. **Return structured data**: Use dicts with clear schemas
3. **Log outside sandbox**: MBrainState operations in wrapper
4. **Fail gracefully**: Always return success/error status
5. **Document the split**: Clear comments about what runs where

## Example: Git Tool Migration

```python
# git.py (runs in sandbox)
async def clone_repository_sandboxed(repo_url: str, folder_name: Optional[str] = None) -> dict:
    """Pure git clone operation."""
    work_path = Path("/work")
    # ... clone logic ...
    return {
        "success": True,
        "message": f"Cloned to /work/{folder_name}",
        "files_count": count_files(repo_path)
    }

# agent_tools.py (runs in host)
async def clone_repository(mbrain: MBrainState, repo_url: str) -> str:
    """Agent-aware wrapper."""
    result = await execute_tool_sandboxed(
        agent_id=mbrain.agent_id,
        # ... sandbox params ...
        tool_function="clone_repository_sandboxed",
        args={"repo_url": repo_url},
        network=True,
        extra_binaries=["/usr/bin/git"]
    )

    if result["success"]:
        mbrain.journal.log(f"Cloned repository: {repo_url}")
        mbrain.task_list.mark_complete("clone_repo")
        return result["message"]
    else:
        mbrain.journal.log(f"Clone failed: {result['error']}")
        mbrain.transition("handle_error")
        return f"Failed: {result['error']}"
```

This pattern maintains security while preserving MBrainState functionality.
